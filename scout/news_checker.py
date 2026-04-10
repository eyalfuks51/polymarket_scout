"""News Check Engine for Polymarket open paper trades.

Uses Claude Sonnet via CLI subprocess with web search to identify recent
probability-shifting news for each open trade position.

When SCOUT_NEWS_LLM=gemini-flash-lite, uses Gemini Flash-Lite API first
with automatic fallback to Claude CLI on failure.

Usage:
    from scout.news_checker import check_all_open_trades, NewsCheckResult
    results = await check_all_open_trades(session)
"""

from __future__ import annotations

import asyncio
import json
import logging
import platform
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sqlalchemy.orm import Session
    from scout.db.models import PaperTradeLogRow

logger = logging.getLogger("scout.news_checker")


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_MODEL = "sonnet"
_MAX_TOKENS = 1024
_MATERIALITY_THRESHOLD_PP = 5.0   # >5pp = material (strict greater-than)
_CLAUDE_BIN = shutil.which("claude") or "claude"
_IS_WINDOWS = platform.system() == "Windows"
_TIMEOUT = 300


# ---------------------------------------------------------------------------
# System prompt
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """You are a news materiality assessor for prediction market positions.

Given a Polymarket market question and the trader's position (YES or NO),
search the web for recent news (last 7 days) relevant to this market's outcome.

Assess whether any news event would shift the market probability by more than 5 percentage points.

You MUST respond with a single valid JSON object:
{
  "articles": ["Headline 1 with source", "Headline 2 with source"],
  "summary": "2-3 sentence plain-English summary of relevant news found",
  "is_material": true | false,
  "direction": "UP" | "DOWN" | null,
  "estimated_shift_pp": 0.0,
  "reasoning": "Explicit reasoning for why this is or is not material, and the estimated shift magnitude"
}

Rules:
- articles: list of 0-5 recent news headlines with source names
- summary: brief summary of the most relevant news found (or "No relevant news found." if none)
- is_material: true ONLY when estimated_shift_pp > 5
- direction: "UP" if news increases YES probability, "DOWN" if it decreases it, null if not material
- estimated_shift_pp: estimated magnitude of probability shift in percentage points (0-100), 0.0 if not material
- reasoning: explicit explanation

Do NOT include any text outside the JSON object.
"""


# ---------------------------------------------------------------------------
# NewsCheckResult dataclass
# ---------------------------------------------------------------------------


@dataclass
class NewsCheckResult:
    """Result of news materiality check for a single paper trade.

    Fields:
        condition_id: Polymarket condition ID for the trade.
        market_question: The market question text.
        side: "YES" or "NO" — the trader's position.
        is_material: True when estimated_shift_pp > 5.0.
        direction: "UP" (news increases YES probability), "DOWN" (decreases it), or None if not material.
        estimated_shift_pp: Estimated probability shift magnitude in pp (0.0 if not material).
        summary: Plain-English summary of relevant news found.
        articles: List of 0-5 news headlines with source names.
        reasoning: LLM's explicit reasoning for materiality verdict.
        checked_at: UTC timestamp when the check was performed.
        llm_provider: Provider used: "claude" | "gemini-flash-lite" | "gemini-flash-lite->claude-fallback".
    """

    condition_id: str
    market_question: str
    side: str                   # "YES" or "NO"
    is_material: bool
    direction: str | None       # "UP", "DOWN", or None
    estimated_shift_pp: float   # 0.0 if not material
    summary: str
    articles: list[str]
    reasoning: str
    checked_at: datetime
    input_tokens: int = 0
    output_tokens: int = 0
    llm_provider: str = "claude"   # "claude" | "gemini-flash-lite" | "gemini-flash-lite->claude-fallback"


# ---------------------------------------------------------------------------
# JSON extraction helper (identical implementation to context_engine.py)
# ---------------------------------------------------------------------------


def _extract_json(text: str) -> dict | None:
    """Extract a JSON object from text that may contain preamble or markdown.

    Tries a direct parse first. If that fails, finds the first '{' and last '}'
    and parses the substring — handles cases where the LLM wraps JSON in
    markdown fences or explanatory text.
    """
    text = text.strip()
    # Fast path: output is already clean JSON
    try:
        result = json.loads(text)
        return result if isinstance(result, dict) else None
    except (json.JSONDecodeError, ValueError):
        pass

    # Strip markdown code fences if present
    if "```" in text:
        text = re.sub(r"```(?:json)?\s*\n?", "", text).strip()
        try:
            result = json.loads(text)
            return result if isinstance(result, dict) else None
        except (json.JSONDecodeError, ValueError):
            pass

    # Last resort: find outer braces
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and start < end:
        try:
            result = json.loads(text[start : end + 1])
            return result if isinstance(result, dict) else None
        except (json.JSONDecodeError, ValueError):
            pass

    return None


# ---------------------------------------------------------------------------
# Response parser
# ---------------------------------------------------------------------------


def _parse_response(
    raw_text: str,
    condition_id: str,
    market_question: str,
    side: str,
) -> NewsCheckResult:
    """Parse Claude CLI result text into a NewsCheckResult.

    Applies materiality threshold independently of the LLM's own is_material
    field to ensure threshold consistency.

    Args:
        raw_text: The raw text string returned by the Claude CLI (result field).
        condition_id: Polymarket condition ID for context.
        market_question: The market question text for context.
        side: "YES" or "NO" — the trader's position.

    Returns:
        Populated NewsCheckResult.

    Raises:
        ValueError: If JSON parsing fails or required fields are missing.
    """
    data = _extract_json(raw_text)

    if data is None:
        raise ValueError(
            f"Failed to parse JSON from CLI response. First 300 chars: {raw_text[:300]}"
        )

    required_fields = ["articles", "summary", "is_material", "direction", "estimated_shift_pp", "reasoning"]
    missing = [f for f in required_fields if f not in data]
    if missing:
        raise ValueError(f"CLI response missing required fields: {missing}")

    # Clamp estimated_shift_pp to [0.0, 100.0]
    raw_shift = float(data["estimated_shift_pp"])
    clamped_shift = max(0.0, min(100.0, raw_shift))
    if raw_shift != clamped_shift:
        logger.warning(
            "estimated_shift_pp=%.2f outside [0, 100] — clamped to %.2f",
            raw_shift,
            clamped_shift,
        )

    # Apply materiality rule from threshold (override LLM's is_material for consistency)
    is_material = clamped_shift > _MATERIALITY_THRESHOLD_PP

    # direction is only meaningful when material
    if is_material:
        raw_direction = data.get("direction")
        if raw_direction not in ("UP", "DOWN"):
            logger.warning(
                "Material result has unexpected direction=%r — keeping as-is",
                raw_direction,
            )
        direction: str | None = raw_direction
    else:
        direction = None

    return NewsCheckResult(
        condition_id=condition_id,
        market_question=market_question,
        side=side,
        is_material=is_material,
        direction=direction,
        estimated_shift_pp=clamped_shift,
        summary=str(data["summary"]),
        articles=list(data["articles"]),
        reasoning=str(data["reasoning"]),
        checked_at=datetime.now(timezone.utc),
    )


# ---------------------------------------------------------------------------
# Provider implementations
# ---------------------------------------------------------------------------


def _call_claude_cli(
    full_prompt: str,
    condition_id: str,
    market_question: str,
    side: str,
) -> tuple[str | None, int, int]:
    """Call Claude CLI subprocess and return raw result text.

    Args:
        full_prompt: Combined system + user prompt string.
        condition_id: Polymarket condition ID (used in error messages).
        market_question: Market question text (used in error messages).
        side: "YES" or "NO" (used in error messages).

    Returns:
        Tuple of (result_text, input_tokens, output_tokens).
        result_text is the raw "result" field from CLI JSON output,
        or None if JSON parse of the stdout wrapper fails.

    Raises:
        ValueError: If CLI times out or returns non-zero exit code.
    """
    cmd = [
        _CLAUDE_BIN,
        "-p",
        "--model", _MODEL,
        "--output-format", "json",
        "--dangerously-skip-permissions",
    ]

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
        stdout, stderr = proc.communicate(input=full_prompt, timeout=_TIMEOUT)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
        raise ValueError(
            f"Claude CLI timed out after {_TIMEOUT}s for news_checker "
            f"(condition_id={condition_id})"
        )

    if proc.returncode != 0:
        raise ValueError(
            f"Claude CLI returned non-zero exit code {proc.returncode} for "
            f"condition_id={condition_id}. stderr: {stderr[:500] if stderr else ''}"
        )

    try:
        data = json.loads(stdout)
    except (json.JSONDecodeError, ValueError):
        return (None, 0, 0)

    result_text = data.get("result", "")
    _u = data.get("usage") or {}
    input_tokens = int(_u.get("input_tokens") or data.get("input_tokens", 0) or 0)
    output_tokens = int(_u.get("output_tokens") or data.get("output_tokens", 0) or 0)
    return (result_text, input_tokens, output_tokens)


def _call_gemini(full_prompt: str) -> tuple[str | None, int, int]:
    """Call Gemini Flash-Lite and return raw result text.

    Args:
        full_prompt: Combined system + user prompt string.

    Returns:
        Tuple of (result_text, input_tokens, output_tokens).
        result_text is None if the Gemini call fails or returns no content.
    """
    from scout.llm.gemini_client import call_gemini_json
    result = call_gemini_json(full_prompt)
    if not result.success:
        return (None, result.input_tokens, result.output_tokens)
    return (result.text, result.input_tokens, result.output_tokens)


# ---------------------------------------------------------------------------
# check_news_for_trade
# ---------------------------------------------------------------------------


async def check_news_for_trade(trade: "PaperTradeLogRow") -> NewsCheckResult:
    """Check recent news for a single open paper trade.

    Dispatches to Gemini Flash-Lite or Claude CLI based on SCOUT_NEWS_LLM env var.
    With SCOUT_NEWS_LLM=gemini-flash-lite, Gemini is tried first with automatic
    fallback to Claude CLI on failure. Default is "claude" (Claude CLI only).

    Args:
        trade: A PaperTradeLogRow with condition_id, market_question, side,
               market_price_at_signal, and resolution_date.

    Returns:
        NewsCheckResult with is_material, direction, estimated_shift_pp, summary,
        and llm_provider reflecting the actual provider used.

    Raises:
        ValueError: If the provider call fails or response cannot be parsed.
    """
    resolution_str = (
        trade.resolution_date.strftime("%Y-%m-%d")
        if trade.resolution_date is not None
        else "Unknown"
    )
    price_pct = trade.market_price_at_signal * 100 if trade.market_price_at_signal is not None else 0.0

    user_prompt = (
        f"Market Question: {trade.market_question}\n\n"
        f"Trader's Position: {trade.side}\n"
        f"Market Price at Signal: {price_pct:.1f}% YES\n"
        f"Resolution Date: {resolution_str}\n\n"
        "Search the web for news in the last 7 days relevant to this market. "
        "Assess whether any news would shift the market probability by more than 5 percentage points."
    )

    full_prompt = SYSTEM_PROMPT + "\n\n" + user_prompt

    from scout.config import get_settings
    settings = get_settings()
    provider = settings.scout_news_llm

    def _dispatch() -> tuple[str | None, int, int, str]:
        if provider == "gemini-flash-lite":
            result_text, in_tok, out_tok = _call_gemini(full_prompt)
            if result_text is None:
                logger.warning(
                    "Gemini failed for condition_id=%s, falling back to Claude CLI",
                    trade.condition_id,
                )
                result_text, in_tok, out_tok = _call_claude_cli(
                    full_prompt, trade.condition_id, trade.market_question, trade.side
                )
                return (result_text, in_tok, out_tok, "gemini-flash-lite->claude-fallback")
            return (result_text, in_tok, out_tok, "gemini-flash-lite")
        else:
            result_text, in_tok, out_tok = _call_claude_cli(
                full_prompt, trade.condition_id, trade.market_question, trade.side
            )
            return (result_text, in_tok, out_tok, "claude")

    result_text, input_tokens, output_tokens, llm_provider_tag = await asyncio.to_thread(_dispatch)

    if result_text is None:
        raise ValueError(
            f"No result text from provider={llm_provider_tag} for condition_id={trade.condition_id}"
        )

    result = _parse_response(result_text, trade.condition_id, trade.market_question, trade.side)
    result.llm_provider = llm_provider_tag
    result.input_tokens = input_tokens
    result.output_tokens = output_tokens
    return result


# ---------------------------------------------------------------------------
# check_all_open_trades
# ---------------------------------------------------------------------------


async def check_all_open_trades(session: "Session") -> list[NewsCheckResult]:
    """Check news for all open paper trades.

    Fetches unresolved trades via get_pending_trades(), calls check_news_for_trade()
    for each, and collects results. Individual failures are logged as warnings
    and represented as a 'failed' result (is_material=False) to avoid aborting
    the whole batch.

    Args:
        session: SQLAlchemy Session — used to query pending trades.

    Returns:
        List of NewsCheckResult, one per open trade. Empty list if no open trades.
    """
    from scout.paper_trader import get_pending_trades

    trades = get_pending_trades(session)
    if not trades:
        return []

    results: list[NewsCheckResult] = []
    for trade in trades:
        try:
            result = await check_news_for_trade(trade)
            results.append(result)
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "News check failed for condition_id=%s: %s",
                trade.condition_id,
                exc,
            )
            # Append a failed sentinel result so the row still appears in output
            results.append(
                NewsCheckResult(
                    condition_id=trade.condition_id,
                    market_question=trade.market_question,
                    side=trade.side,
                    is_material=False,
                    direction=None,
                    estimated_shift_pp=0.0,
                    summary=f"News check failed: {exc}",
                    articles=[],
                    reasoning="N/A — subprocess error",
                    checked_at=datetime.now(timezone.utc),
                    llm_provider="unknown",
                )
            )

    return results
