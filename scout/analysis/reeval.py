"""Position re-evaluation agent: re-assess open positions against fresh news.

Queries open positions, invokes Claude for each via a dedicated re-evaluation
prompt, and persists results to position_reevals table.
"""

from __future__ import annotations

import asyncio
import datetime
import json
import logging
import os
import platform
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.orm import Session

from scout.analysis.claude_runner import ClaudeRunner, _extract_json
from scout.db.models import MarketRow, PositionReevalRow, PositionRow, RecommendationRow

logger = logging.getLogger("scout.analysis.reeval")

_CLAUDE_BIN = shutil.which("claude") or "claude"
_IS_WINDOWS = platform.system() == "Windows"
_PROMPTS_DIR = Path(__file__).resolve().parent.parent.parent / "prompts"
_REEVAL_PROMPT = _PROMPTS_DIR / "reeval_position.md"


# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------


@dataclass
class ReevalResult:
    """Result of a single position re-evaluation."""

    condition_id: str
    question: str
    original_probability: float
    new_probability: int
    probability_shift: float
    reasoning: str
    news_summary: str
    material_change: bool


# ---------------------------------------------------------------------------
# JSON schema for re-evaluation (extends standard schema with news_summary)
# ---------------------------------------------------------------------------

REEVAL_JSON_SCHEMA: dict = {
    "type": "object",
    "title": "ReevalAnalysis",
    "required": [
        "probability",
        "confidence",
        "reasoning",
        "risks",
        "recommended_side",
        "news_summary",
    ],
    "additionalProperties": False,
    "properties": {
        "probability": {
            "type": "integer",
            "minimum": 1,
            "maximum": 99,
            "description": "Updated probability the answer is YES (1-99).",
        },
        "confidence": {
            "type": "string",
            "enum": ["LOW", "MEDIUM", "HIGH"],
            "description": "Confidence in the updated estimate.",
        },
        "reasoning": {
            "type": "string",
            "description": "Explanation of the updated probability estimate.",
        },
        "risks": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Key risk factors and uncertainties.",
        },
        "recommended_side": {
            "type": "string",
            "enum": ["YES", "NO", "SKIP"],
            "description": "Recommended trade direction given updated estimate.",
        },
        "news_summary": {
            "type": "string",
            "description": "Summary of recent news that informed this re-evaluation.",
        },
    },
}


# ---------------------------------------------------------------------------
# PositionReEvaluator
# ---------------------------------------------------------------------------


class PositionReEvaluator:
    """Re-evaluates open positions against fresh news using Claude.

    Uses a dedicated re-evaluation prompt template (reeval_position.md) that
    asks Claude to search for recent news and provide an updated probability
    estimate plus a news_summary field not present in standard ClaudeAnalysis.
    """

    def __init__(
        self,
        session: Session,
        runner: ClaudeRunner | None = None,
        model: str | None = None,
        timeout: int = 180,
    ) -> None:
        """Initialise the re-evaluator.

        Args:
            session: SQLAlchemy session for DB reads/writes.
            runner: Optional ClaudeRunner (injected for testability).
            model: Model name. Defaults to SCOUT_REEVAL_MODEL env var, then "sonnet".
            timeout: Subprocess timeout in seconds.
        """
        self.session = session
        self.runner = runner or ClaudeRunner()
        self.model = model or os.environ.get("SCOUT_REEVAL_MODEL", "sonnet")
        self.timeout = timeout

    # ------------------------------------------------------------------
    # Private: low-level Claude invocation returning raw dict
    # ------------------------------------------------------------------

    async def _invoke_reeval(self, prompt: str) -> dict | None:
        """Invoke Claude CLI and return raw dict including news_summary.

        Replicates ClaudeRunner.invoke() but returns the full parsed dict
        (including news_summary) rather than a ClaudeAnalysis dataclass
        (which doesn't have news_summary).

        Args:
            prompt: Rendered re-evaluation prompt string.

        Returns:
            Parsed dict with all fields on success, or None on any error.
        """
        cmd = [
            _CLAUDE_BIN,
            "-p",
            "--model",
            self.model,
            "--output-format",
            "json",
            "--dangerously-skip-permissions",
        ]

        loop = asyncio.get_event_loop()
        proc = None

        def _run_subprocess():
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
            try:
                stdout, stderr = proc.communicate(input=prompt, timeout=self.timeout)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise
            return subprocess.CompletedProcess(cmd, proc.returncode, stdout, stderr)

        try:
            result = await loop.run_in_executor(None, _run_subprocess)
        except subprocess.TimeoutExpired:
            logger.error(
                "claude CLI timed out after %ds for re-evaluation (model=%s)",
                self.timeout,
                self.model,
            )
            return None
        except asyncio.CancelledError:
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
        logger.debug("Raw claude re-eval output: %s", stdout[:500])

        data = _extract_json(stdout)
        if data is None:
            logger.error(
                "Failed to parse claude CLI output as JSON. First 300 chars: %s",
                stdout[:300],
            )
            return None

        # --output-format json wraps response in {"result": "...", ...}
        if isinstance(data, dict) and "result" in data:
            result_text = data["result"]
            logger.debug("claude result field (first 300 chars): %s", str(result_text)[:300])
            if isinstance(result_text, str):
                structured = _extract_json(result_text)
            elif isinstance(result_text, dict):
                structured = result_text
            else:
                logger.error("Unexpected result type: %s", type(result_text))
                return None
        elif isinstance(data, dict) and "probability" in data:
            structured = data
        else:
            logger.error(
                "claude CLI output missing 'result' key. Keys: %s",
                list(data.keys()) if isinstance(data, dict) else type(data),
            )
            return None

        if structured is None or not isinstance(structured, dict):
            logger.error("Failed to parse re-eval analysis JSON from result field")
            return None

        # Validate required fields
        required = {"probability", "confidence", "reasoning", "risks", "recommended_side", "news_summary"}
        missing = required - set(structured.keys())
        if missing:
            logger.error("Re-eval response missing required fields: %s", missing)
            return None

        return structured

    # ------------------------------------------------------------------
    # Public: evaluate a single position
    # ------------------------------------------------------------------

    async def evaluate_position(self, position: PositionRow) -> ReevalResult | None:
        """Re-evaluate a single open position against fresh news.

        Queries the market and most recent recommendation for context, renders
        the re-evaluation prompt, calls Claude, and persists the result.

        Args:
            position: Open PositionRow to re-evaluate.

        Returns:
            ReevalResult on success, or None if Claude returned an error.
        """
        # Fetch market details
        market = (
            self.session.query(MarketRow)
            .filter_by(condition_id=position.condition_id)
            .first()
        )
        if market is None:
            logger.warning(
                "No market found for condition_id=%s, skipping re-evaluation",
                position.condition_id,
            )
            return None

        # Fetch most recent recommendation for original probability + reasoning
        rec = (
            self.session.query(RecommendationRow)
            .filter_by(condition_id=position.condition_id)
            .order_by(RecommendationRow.created_at.desc())
            .first()
        )
        original_probability: float = rec.ai_probability if rec else 50.0
        original_reasoning: str = rec.reasoning if rec else "No original reasoning available."

        # Compute hours to expiry
        now = datetime.datetime.now(datetime.timezone.utc)
        end_date = market.end_date
        if end_date.tzinfo is None:
            end_date = end_date.replace(tzinfo=datetime.timezone.utc)
        hours_to_expiry = max(0.0, (end_date - now).total_seconds() / 3600.0)

        # Render re-evaluation prompt
        template = _REEVAL_PROMPT.read_text(encoding="utf-8")
        prompt = template.format(
            question=market.question,
            description=market.description,
            hours_to_expiry=hours_to_expiry,
            original_probability=int(original_probability),
            original_reasoning=original_reasoning,
            side=position.side,
        )

        # Invoke Claude
        raw = await self._invoke_reeval(prompt)
        if raw is None:
            logger.warning(
                "Re-evaluation failed for condition_id=%s (Claude returned None)",
                position.condition_id,
            )
            return None

        new_probability: int = int(raw["probability"])
        probability_shift: float = float(new_probability) - original_probability
        material_change: bool = abs(probability_shift) > 10

        # Persist result
        reeval_row = PositionReevalRow(
            condition_id=position.condition_id,
            original_probability=original_probability,
            new_probability=float(new_probability),
            probability_shift=probability_shift,
            reasoning=str(raw.get("reasoning", "")),
            news_summary=str(raw.get("news_summary", "")),
            material_change=material_change,
        )
        self.session.add(reeval_row)
        self.session.commit()

        logger.info(
            "Re-evaluated condition_id=%s: %.0f%% -> %d%% (shift=%.1f, material=%s)",
            position.condition_id,
            original_probability,
            new_probability,
            probability_shift,
            material_change,
        )

        return ReevalResult(
            condition_id=position.condition_id,
            question=market.question,
            original_probability=original_probability,
            new_probability=new_probability,
            probability_shift=probability_shift,
            reasoning=str(raw.get("reasoning", "")),
            news_summary=str(raw.get("news_summary", "")),
            material_change=material_change,
        )

    # ------------------------------------------------------------------
    # Public: evaluate all open positions
    # ------------------------------------------------------------------

    async def evaluate_all_open(
        self,
        notifier: "TelegramNotifier | None" = None,
    ) -> list[ReevalResult]:
        """Re-evaluate all open positions.

        Queries all PositionRow with status="open" and runs evaluate_position()
        for each. Skips positions where Claude returns None (logs warning).
        Sends a Telegram alert for each material change if a notifier is provided.
        Alert failures are non-fatal: logged at WARNING level and execution continues.

        Args:
            notifier: Optional TelegramNotifier for sending re-eval alerts.
                If None, no alerts are sent.

        Returns:
            List of ReevalResult for successfully re-evaluated positions.
        """
        open_positions = (
            self.session.query(PositionRow).filter_by(status="open").all()
        )
        logger.info("Re-evaluating %d open positions", len(open_positions))

        results: list[ReevalResult] = []
        for position in open_positions:
            result = await self.evaluate_position(position)
            if result is not None:
                results.append(result)
                if result.material_change and notifier is not None:
                    try:
                        await notifier.send_reeval_alert(
                            question=result.question,
                            side=position.side,
                            original_probability=result.original_probability,
                            new_probability=result.new_probability,
                            probability_shift=result.probability_shift,
                            news_summary=result.news_summary,
                        )
                    except Exception as exc:  # noqa: BLE001
                        logger.warning(
                            "Telegram re-eval alert failed for condition_id=%s: %s",
                            result.condition_id,
                            exc,
                        )
            else:
                logger.warning(
                    "Skipped re-evaluation for condition_id=%s", position.condition_id
                )

        logger.info(
            "Re-evaluation complete: %d/%d positions processed",
            len(results),
            len(open_positions),
        )
        return results
