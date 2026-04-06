"""Claude CLI subprocess wrapper for two-tier AI analysis.

Invokes the claude CLI via subprocess using asyncio.run_in_executor so the
event loop is never blocked during long-running (60-180s) Claude calls.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import platform
import re
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger("scout.analysis.claude_runner")

# On Windows, subprocess.run(["claude", ...]) can't find "claude.cmd".
# Resolve the full path once at import time via shutil.which.
_CLAUDE_BIN = shutil.which("claude") or "claude"
_IS_WINDOWS = platform.system() == "Windows"


def _extract_json(text: str) -> dict | list | None:
    """Extract a JSON object from text that may contain preamble or markdown.

    Tries a direct parse first. If that fails, finds the first '{' and last '}'
    and parses the substring — handles cases where the CLI wraps JSON in
    markdown fences or explanatory text.
    """
    text = text.strip()
    # Fast path: output is already clean JSON
    try:
        return json.loads(text)
    except (json.JSONDecodeError, ValueError):
        pass

    # Strip markdown code fences if present
    if "```" in text:
        # Remove ```json ... ``` wrappers
        text = re.sub(r"```(?:json)?\s*\n?", "", text).strip()
        try:
            return json.loads(text)
        except (json.JSONDecodeError, ValueError):
            pass

    # Last resort: extract the outermost { ... } substring
    first = text.find("{")
    last = text.rfind("}")
    if first != -1 and last > first:
        try:
            return json.loads(text[first : last + 1])
        except (json.JSONDecodeError, ValueError):
            pass

    return None

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

_PROMPTS_DIR = Path(__file__).resolve().parent.parent.parent / "prompts"

# ---------------------------------------------------------------------------
# JSON Schema for --json-schema flag
# ---------------------------------------------------------------------------

JSON_SCHEMA: dict = {
    "type": "object",
    "title": "ClaudeAnalysis",
    "required": ["probability", "confidence", "reasoning", "risks", "recommended_side"],
    "additionalProperties": False,
    "properties": {
        "probability": {
            "type": "integer",
            "minimum": 1,
            "maximum": 99,
            "description": "Probability the answer is YES (1-99).",
        },
        "confidence": {
            "type": "string",
            "enum": ["LOW", "MEDIUM", "HIGH"],
            "description": "Confidence in the estimate.",
        },
        "reasoning": {
            "type": "string",
            "description": "Explanation of the probability estimate.",
        },
        "risks": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Key risk factors and uncertainties.",
        },
        "recommended_side": {
            "type": "string",
            "enum": ["YES", "NO", "SKIP"],
            "description": "Recommended trade direction.",
        },
    },
}

# Pattern to detect price-like numbers near price/trading context words (anchoring bias).
# Matches decimal numbers with 2+ decimal places (e.g. "0.73", "73.50").
_PRICE_PATTERN = re.compile(r"\b\d+\.\d{2,}\b")
_PRICE_CONTEXT_WORDS = re.compile(
    r"\b(price|prices|trading|trades|traded|currently|market)\b",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# Dataclass
# ---------------------------------------------------------------------------


@dataclass
class ClaudeUsage:
    """Token usage and cost from a single Claude CLI invocation."""

    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


@dataclass
class ClaudeAnalysis:
    """Structured output from a Claude analysis invocation."""

    probability: int
    confidence: str
    reasoning: str
    risks: list[str]
    recommended_side: str


# ---------------------------------------------------------------------------
# Runner class
# ---------------------------------------------------------------------------


class ClaudeRunner:
    """Wraps the claude CLI for async, non-blocking two-tier analysis."""

    def __init__(
        self,
        tier1_model: str | None = None,
        tier2_model: str | None = None,
        timeout: int = 300,
        max_description_chars: int = 2000,
    ) -> None:
        """Initialise the runner.

        Args:
            tier1_model: Model name for Tier 1 (Sonnet). Defaults to
                SCOUT_TIER1_MODEL env var, then "sonnet".
            tier2_model: Model name for Tier 2 (Opus). Defaults to
                SCOUT_TIER2_MODEL env var, then "opus".
            timeout: Subprocess timeout in seconds.
            max_description_chars: Truncation limit for market descriptions.
        """
        self.tier1_model = tier1_model or os.environ.get(
            "SCOUT_TIER1_MODEL", "sonnet"
        )
        self.tier2_model = tier2_model or os.environ.get(
            "SCOUT_TIER2_MODEL", "opus"
        )
        self.timeout = timeout
        self.max_description_chars = max_description_chars

        # Token usage tracking: accumulated across all invocations
        self.usage: dict[str, dict[str, float]] = {
            "tier1": {"calls": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0},
            "tier2": {"calls": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0},
        }

    # ------------------------------------------------------------------
    # Prompt rendering
    # ------------------------------------------------------------------

    def render_prompt(self, template_path: Path, market: dict) -> str:
        """Read prompt template and render it with market data.

        Sanitizes the description by removing price-like numbers that appear
        near price/trading context words to prevent anchoring bias (AI-01).

        Args:
            template_path: Path to the Markdown prompt template.
            market: Market dict with question, description, hours_to_expiry.

        Returns:
            Rendered prompt string ready for claude CLI.
        """
        template = template_path.read_text(encoding="utf-8")

        description = str(market.get("description", ""))

        # Truncate to max_description_chars to avoid prompt bloat
        if len(description) > self.max_description_chars:
            description = description[: self.max_description_chars] + " [...]"

        # Sanitize price-like patterns near price/trading context words
        description = self._sanitize_prices(description)

        return template.format(
            question=market.get("question", ""),
            description=description,
            hours_to_expiry=float(market.get("hours_to_expiry", 0)),
        )

    def _sanitize_prices(self, text: str) -> str:
        """Remove price-like decimal numbers near price/trading context words.

        Scans for decimal numbers with 2+ decimal places and removes them if
        any price context word appears within a 100-character window around
        the match, to prevent the AI from being anchored to market prices.

        Args:
            text: Raw description text.

        Returns:
            Sanitized text with price-revealing numbers redacted.
        """
        result = []
        last_end = 0
        for match in _PRICE_PATTERN.finditer(text):
            start, end = match.start(), match.end()
            # Look at a 100-char window around the match
            window_start = max(0, start - 100)
            window_end = min(len(text), end + 100)
            window = text[window_start:window_end]
            if _PRICE_CONTEXT_WORDS.search(window):
                # Replace price-like number with [REDACTED]
                result.append(text[last_end:start])
                result.append("[REDACTED]")
                last_end = end
            # else: keep the number as-is
        result.append(text[last_end:])
        return "".join(result)

    # ------------------------------------------------------------------
    # Core invocation (async, non-blocking)
    # ------------------------------------------------------------------

    async def invoke(self, prompt: str, model: str) -> ClaudeAnalysis | None:
        """Invoke the claude CLI and parse the structured JSON response.

        Uses subprocess.Popen (not subprocess.run) so the process handle is
        accessible for cancellation cleanup — when the asyncio task is
        cancelled (e.g. Ctrl+C, pipeline shutdown), the subprocess is killed
        immediately to prevent orphaned processes.

        Args:
            prompt: Rendered prompt string to send via -p.
            model: Model name string (e.g. "claude-sonnet-4-5").

        Returns:
            ClaudeAnalysis dataclass on success, or None on any error.
        """
        cmd = [
            _CLAUDE_BIN,
            "-p",
            "--model",
            model,
            "--output-format",
            "json",
            "--max-turns",
            "6",
            "--dangerously-skip-permissions",
        ]

        loop = asyncio.get_event_loop()
        proc = None

        def _run_subprocess(prompt_text: str):
            nonlocal proc
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                shell=_IS_WINDOWS,
            )
            _start = time.monotonic()
            try:
                stdout, stderr = proc.communicate(input=prompt_text, timeout=self.timeout)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise
            _elapsed = time.monotonic() - _start
            if _elapsed > 120:
                logger.warning(
                    "Slow claude invocation: %.0fs for model %s (threshold 120s)",
                    _elapsed,
                    model,
                )
            return subprocess.CompletedProcess(cmd, proc.returncode, stdout, stderr)

        try:
            result = await loop.run_in_executor(None, _run_subprocess, prompt)
        except subprocess.TimeoutExpired:
            logger.error("claude CLI timed out after %ds for model %s", self.timeout, model)
            return None
        except asyncio.CancelledError:
            # Kill subprocess if task is cancelled (Ctrl+C, pipeline shutdown)
            if proc is not None and proc.poll() is None:
                proc.kill()
                proc.wait()
                logger.warning("Killed claude subprocess due to task cancellation")
            raise

        if result.returncode != 0:
            logger.error(
                "claude CLI returned non-zero exit code %d. stderr: %s",
                result.returncode,
                result.stderr[:500] if result.stderr else "",
            )
            return None

        stdout = result.stdout or ""
        logger.debug("Raw claude output: %s", stdout[:500])

        data = _extract_json(stdout)
        if data is None:
            logger.error(
                "Failed to parse claude CLI output as JSON. First 300 chars: %s",
                stdout[:300],
            )
            return None

        # Parse token usage from the wrapper (if present)
        last_usage = ClaudeUsage()
        if isinstance(data, dict):
            last_usage = ClaudeUsage(
                input_tokens=data.get("input_tokens", 0) or 0,
                output_tokens=data.get("output_tokens", 0) or 0,
                cost_usd=data.get("total_cost_usd", 0.0) or 0.0,
            )

        # --output-format json wraps the AI response in {"result": "...", ...}.
        # The "result" value is a text string containing the JSON we asked for.
        if isinstance(data, dict) and "result" in data:
            result_text = data["result"]
            logger.debug("claude result field (first 300 chars): %s", str(result_text)[:300])
            # result is a text string — parse the inner JSON
            if isinstance(result_text, str):
                structured = _extract_json(result_text)
                if structured is None:
                    logger.warning(
                        "Non-JSON result from model %s; retrying once with strict prompt",
                        model,
                    )
                    retry_prompt = (
                        "CRITICAL: Your previous response was not valid JSON. "
                        "You MUST respond with ONLY a valid JSON object. "
                        "Start with { and end with }. No preamble, no markdown.\n\n"
                        + prompt
                    )
                    try:
                        retry_cp = await loop.run_in_executor(
                            None, _run_subprocess, retry_prompt
                        )
                    except subprocess.TimeoutExpired:
                        logger.error(
                            "Retry timed out after %ds for model %s", self.timeout, model
                        )
                        return None
                    if retry_cp.returncode != 0:
                        logger.error(
                            "Retry returned non-zero exit code %d", retry_cp.returncode
                        )
                        return None
                    retry_raw = _extract_json(retry_cp.stdout or "")
                    if isinstance(retry_raw, dict) and "result" in retry_raw:
                        _rt = retry_raw["result"]
                        structured = _extract_json(_rt) if isinstance(_rt, str) else (
                            _rt if isinstance(_rt, dict) else None
                        )
                    elif isinstance(retry_raw, dict) and "probability" in retry_raw:
                        structured = retry_raw
                    if structured is None:
                        logger.error(
                            "Retry also returned non-JSON for model %s; giving up", model
                        )
                        return None
            elif isinstance(result_text, dict):
                structured = result_text
            else:
                logger.error("Unexpected result type: %s", type(result_text))
                return None
        elif isinstance(data, dict) and "probability" in data:
            # Direct analysis object (no wrapper)
            structured = data
        else:
            logger.error(
                "claude CLI output missing 'result' key. Keys: %s",
                list(data.keys()) if isinstance(data, dict) else type(data),
            )
            return None

        if structured is None or not isinstance(structured, dict):
            logger.error("Failed to parse analysis JSON from result field")
            return None

        self._last_usage = last_usage

        try:
            return ClaudeAnalysis(**structured)
        except (TypeError, KeyError) as exc:
            logger.error("Failed to construct ClaudeAnalysis from result: %s", exc)
            return None

    # ------------------------------------------------------------------
    # Tier-specific entry points
    # ------------------------------------------------------------------

    def _accumulate_usage(self, tier: str) -> None:
        """Add the last invocation's usage to the running tier total."""
        usage = getattr(self, "_last_usage", None)
        if usage is None:
            return
        bucket = self.usage[tier]
        bucket["calls"] += 1
        bucket["input_tokens"] += usage.input_tokens
        bucket["output_tokens"] += usage.output_tokens
        bucket["cost_usd"] += usage.cost_usd

    def get_usage_summary(self) -> dict:
        """Return accumulated usage stats for logging and notifications.

        Returns:
            Dict with tier1, tier2 breakdowns and totals.
        """
        t1 = self.usage["tier1"]
        t2 = self.usage["tier2"]
        return {
            "tier1": dict(t1),
            "tier2": dict(t2),
            "total_calls": int(t1["calls"] + t2["calls"]),
            "total_input_tokens": int(t1["input_tokens"] + t2["input_tokens"]),
            "total_output_tokens": int(t1["output_tokens"] + t2["output_tokens"]),
            "total_cost_usd": round(t1["cost_usd"] + t2["cost_usd"], 4),
        }

    async def run_tier1(self, market: dict) -> ClaudeAnalysis | None:
        """Run Tier 1 (Sonnet) scan for the given market.

        Args:
            market: Market dict with question, description, hours_to_expiry.

        Returns:
            ClaudeAnalysis on success, None on error.
        """
        template_path = _PROMPTS_DIR / "tier1_scan.md"
        prompt = self.render_prompt(template_path, market)
        logger.info("Tier 1 scan for condition_id=%s", market.get("condition_id"))
        result = await self.invoke(prompt, self.tier1_model)
        self._accumulate_usage("tier1")
        return result

    async def run_tier2(self, market: dict) -> ClaudeAnalysis | None:
        """Run Tier 2 (Opus) deep analysis for the given market.

        Tier 2 is fully independent — it receives the same price-blind
        prompt as Tier 1 with no Sonnet reasoning shared (AI-01).

        Args:
            market: Market dict with question, description, hours_to_expiry.

        Returns:
            ClaudeAnalysis on success, None on error.
        """
        template_path = _PROMPTS_DIR / "tier2_deep.md"
        prompt = self.render_prompt(template_path, market)
        logger.info("Tier 2 deep analysis for condition_id=%s", market.get("condition_id"))
        result = await self.invoke(prompt, self.tier2_model)
        self._accumulate_usage("tier2")
        return result
