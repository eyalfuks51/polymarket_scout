"""Claude CLI subprocess wrapper for two-tier AI analysis.

Invokes the claude CLI via subprocess using asyncio.run_in_executor so the
event loop is never blocked during long-running (60-180s) Claude calls.
"""

from __future__ import annotations

import asyncio
import functools
import json
import logging
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger("scout.analysis.claude_runner")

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
        timeout: int = 180,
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
            "SCOUT_TIER1_MODEL", "claude-sonnet-4-5"
        )
        self.tier2_model = tier2_model or os.environ.get(
            "SCOUT_TIER2_MODEL", "claude-opus-4-5"
        )
        self.timeout = timeout
        self.max_description_chars = max_description_chars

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

        CRITICAL: This method is async and uses asyncio.run_in_executor to
        offload the blocking subprocess.run call to a thread pool.  This
        prevents the event loop from freezing for the 60-180 seconds that
        Claude takes to respond (RESEARCH.md Pitfall 2).

        Args:
            prompt: Rendered prompt string to send via -p.
            model: Model name string (e.g. "claude-sonnet-4-5").

        Returns:
            ClaudeAnalysis dataclass on success, or None on any error.
        """
        cmd = [
            "claude",
            "-p",
            prompt,
            "--model",
            model,
            "--output-format",
            "json",
            "--json-schema",
            json.dumps(JSON_SCHEMA),
            "--allowedTools",
            "WebSearch",
        ]

        loop = asyncio.get_event_loop()
        try:
            result = await loop.run_in_executor(
                None,
                functools.partial(
                    subprocess.run,
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=self.timeout,
                ),
            )
        except subprocess.TimeoutExpired:
            logger.error("claude CLI timed out after %ds for model %s", self.timeout, model)
            return None

        if result.returncode != 0:
            logger.error(
                "claude CLI returned non-zero exit code %d. stderr: %s",
                result.returncode,
                result.stderr[:500] if result.stderr else "",
            )
            return None

        try:
            data = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            logger.error("Failed to parse claude CLI output as JSON: %s", exc)
            return None

        try:
            structured = data["structured_output"]
        except KeyError:
            logger.error(
                "claude CLI output missing 'structured_output' key. Keys: %s",
                list(data.keys()) if isinstance(data, dict) else type(data),
            )
            return None

        try:
            return ClaudeAnalysis(**structured)
        except (TypeError, KeyError) as exc:
            logger.error("Failed to construct ClaudeAnalysis from structured_output: %s", exc)
            return None

    # ------------------------------------------------------------------
    # Tier-specific entry points
    # ------------------------------------------------------------------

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
        return await self.invoke(prompt, self.tier1_model)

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
        return await self.invoke(prompt, self.tier2_model)
