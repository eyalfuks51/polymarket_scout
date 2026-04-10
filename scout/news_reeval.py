"""News-based re-evaluation engine. Produces HOLD/ADD/EXIT decisions via Bear/Bull Sonnet mini-debate."""

from __future__ import annotations

import asyncio
import json
import logging
import platform
import shutil
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy.orm import Session

from scout.news_checker import _extract_json
from scout.db.models import PaperTradeLogRow

if TYPE_CHECKING:
    from scout.whale_signals import WhaleSignalResult

logger = logging.getLogger("scout.news_reeval")


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_MODEL = "sonnet"           # Mini-debate uses Sonnet (speed over depth)
_CLAUDE_BIN = shutil.which("claude") or "claude"
_IS_WINDOWS = platform.system() == "Windows"
_TIMEOUT = 300
_MATERIALITY_THRESHOLD_PP = 5.0   # strict greater-than (same as news_checker)
_MIN_SPREAD_PP = 3.0              # spread below this = EXIT (edge gone)


# ---------------------------------------------------------------------------
# System prompts
# ---------------------------------------------------------------------------

BEAR_SYSTEM_PROMPT = """You are a skeptical adversarial analyst re-evaluating an open prediction market position
in light of breaking news.

You have been given:
1. The market question and the trader's current position (YES or NO)
2. The trader's original fair value estimate
3. A summary of recent material news about this market

Your job: Make the STRONGEST possible case that this news is BAD for the position.
Search the web if needed to verify or supplement the news provided.

Respond with a single valid JSON object:
{
  "failure_argument": "150-300 word argument for why this news hurts the position",
  "estimated_yes_prob": 0.45,
  "reasoning": "One-sentence explanation of the key risk this news introduces"
}

Rules:
- failure_argument: forceful, specific, 150-300 words
- estimated_yes_prob: your probability estimate that market resolves YES (float [0.0, 1.0])
- reasoning: one sentence
Do NOT output any text outside the JSON object."""

BULL_SYSTEM_PROMPT = """You are an optimistic adversarial analyst re-evaluating an open prediction market position
in light of breaking news.

You have been given:
1. The market question and the trader's current position (YES or NO)
2. The trader's original fair value estimate
3. A summary of recent material news about this market

Your job: Make the STRONGEST possible case that this news is GOOD for the position (or at worst, neutral).
Search the web if needed to verify or supplement the news provided.

Respond with a single valid JSON object:
{
  "success_argument": "150-300 word argument for why this news helps or doesn't hurt the position",
  "estimated_yes_prob": 0.72,
  "reasoning": "One-sentence explanation of the key tailwind or mitigating factor"
}

Rules:
- success_argument: forceful, specific, 150-300 words
- estimated_yes_prob: your probability estimate that market resolves YES (float [0.0, 1.0])
- reasoning: one sentence
Do NOT output any text outside the JSON object."""


# ---------------------------------------------------------------------------
# ReEvalResult dataclass
# ---------------------------------------------------------------------------


@dataclass
class ReEvalResult:
    """Result of Bear/Bull mini-debate re-evaluation for an open paper trade.

    Fields:
        condition_id: Polymarket condition ID.
        market_question: The market question text.
        side: "YES" or "NO" — the trader's current position.
        original_fair_value: fair_value_phase1 from trade row (decimal, e.g. 0.72).
        updated_fair_value: Synthesized from Bear/Bull probability estimates (decimal).
        delta_pp: (updated_fair_value - original_fair_value) * 100. Positive = YES more likely.
        action: "HOLD", "ADD", or "EXIT".
        reasoning: One-paragraph synthesis explanation.
        news_summary: Passed-through from NewsCheckResult.summary.
        bear_argument: Bear agent's failure_argument.
        bull_argument: Bull agent's success_argument.
        bear_prob: Bear's estimated YES probability (decimal).
        bull_prob: Bull's estimated YES probability (decimal).
        exit_reason: "news_stop_loss" | "news_take_profit" | None.
        checked_at: UTC timestamp when the re-evaluation was performed.
        llm_provider: Provider used: "claude" | "gemini-flash-lite" | "gemini-flash-lite->claude-fallback".
    """

    condition_id: str
    market_question: str
    side: str                    # "YES" or "NO"
    original_fair_value: float   # fair_value_phase1 from trade row (decimal)
    updated_fair_value: float    # synthesized from Bear/Bull estimates (decimal)
    delta_pp: float              # (updated - original) * 100, positive = toward YES
    action: str                  # "HOLD", "ADD", or "EXIT"
    reasoning: str               # One-paragraph synthesis explanation
    news_summary: str            # Passed-through from NewsCheckResult.summary
    bear_argument: str           # Bear agent's failure_argument
    bull_argument: str           # Bull agent's success_argument
    bear_prob: float             # Bear's estimated YES probability (decimal)
    bull_prob: float             # Bull's estimated YES probability (decimal)
    exit_reason: str | None      # "news_stop_loss" | "news_take_profit" | None
    checked_at: datetime
    bear_input_tokens: int = 0
    bear_output_tokens: int = 0
    bull_input_tokens: int = 0
    bull_output_tokens: int = 0
    llm_provider: str = "claude"   # "claude" | "gemini-flash-lite" | "gemini-flash-lite->claude-fallback"


# ---------------------------------------------------------------------------
# _compute_action — pure Python, no LLM calls
# ---------------------------------------------------------------------------


def _compute_action(
    delta_pp: float,
    side: str,
    spread: float | None,
) -> tuple[str, str | None]:
    """Determine HOLD/ADD/EXIT action from delta_pp, position side, and current spread.

    Args:
        delta_pp: Updated minus original fair value in percentage points.
                  Positive = market should be higher (YES more likely).
        side: "YES" or "NO" — the trader's current position.
        spread: Updated fair value minus current market price (decimal).
                None = fail-closed (no data available).

    Returns:
        Tuple of (action, exit_reason) where:
        - action: "HOLD", "ADD", or "EXIT"
        - exit_reason: "news_stop_loss", "news_take_profit", or None
    """
    # Spread check first: fail-closed on None or edge evaporated
    if spread is None or (spread * 100) < _MIN_SPREAD_PP:
        if spread is None:
            exit_reason = "news_stop_loss"
        else:
            # Edge gone — if price moved toward us, it's a take profit
            exit_reason = "news_take_profit" if delta_pp > 0 else "news_stop_loss"
        return ("EXIT", exit_reason)

    # Determine if delta_pp is "toward" or "against" the position
    # delta_pp > 0 means YES is more likely (market moving UP)
    # For YES position: UP = toward, DOWN = against
    # For NO position:  UP = against, DOWN = toward
    if side == "YES":
        toward = delta_pp
    else:
        toward = -delta_pp  # flip for NO trades

    if toward > _MATERIALITY_THRESHOLD_PP:
        return ("ADD", None)
    elif toward < -_MATERIALITY_THRESHOLD_PP:
        # Moving against our position — EXIT
        if delta_pp > 0:
            # YES moved up, but we hold NO → take profit (our NO position is losing)
            return ("EXIT", "news_stop_loss")
        else:
            # YES moved down → stop loss for YES holders
            return ("EXIT", "news_stop_loss")
    else:
        return ("HOLD", None)


# ---------------------------------------------------------------------------
# _parse_agent_response
# ---------------------------------------------------------------------------


def _parse_agent_response(raw_text: str, agent: str) -> dict:
    """Parse Bear or Bull agent response JSON.

    Args:
        raw_text: Raw text from the Claude CLI result field.
        agent: "bear" or "bull" — determines which fields are required.

    Returns:
        Parsed dict with required fields present and estimated_yes_prob clamped to [0.0, 1.0].

    Raises:
        ValueError: If JSON parsing fails or required fields are missing.
    """
    data = _extract_json(raw_text)
    if data is None:
        raise ValueError(
            f"Failed to parse JSON from {agent} agent response. "
            f"First 300 chars: {raw_text[:300]}"
        )

    if agent == "bear":
        required_fields = ["failure_argument", "estimated_yes_prob", "reasoning"]
    else:
        required_fields = ["success_argument", "estimated_yes_prob", "reasoning"]

    missing = [f for f in required_fields if f not in data]
    if missing:
        raise ValueError(
            f"{agent.capitalize()} agent response missing required fields: {missing}"
        )

    # Clamp estimated_yes_prob to [0.0, 1.0]
    raw_prob = float(data["estimated_yes_prob"])
    clamped_prob = max(0.0, min(1.0, raw_prob))
    if raw_prob != clamped_prob:
        logger.warning(
            "%s agent estimated_yes_prob=%.4f outside [0, 1] — clamped to %.4f",
            agent,
            raw_prob,
            clamped_prob,
        )
    data["estimated_yes_prob"] = clamped_prob
    return data


# ---------------------------------------------------------------------------
# Provider implementations
# ---------------------------------------------------------------------------


def _call_agent_claude_cli(system_prompt: str, user_prompt: str, agent: str) -> tuple[dict, int, int]:
    """Call a Bear or Bull Claude Sonnet agent via CLI subprocess.

    Synchronous — intended to be wrapped in asyncio.to_thread() by the caller.

    Args:
        system_prompt: Bear or Bull system prompt string.
        user_prompt: Market context and news summary.
        agent: "bear" or "bull" — used in error messages and response parsing.

    Returns:
        Tuple of (parsed_response_dict, input_tokens, output_tokens).

    Raises:
        ValueError: If the CLI times out, returns non-zero exit code, or response
                    cannot be parsed.
    """
    full_prompt = system_prompt + "\n\n" + user_prompt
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
        raise ValueError(f"Claude CLI timed out for {agent} agent")

    if proc.returncode != 0:
        raise ValueError(
            f"Claude CLI error for {agent} agent: {stderr[:300] if stderr else ''}"
        )

    data = json.loads(stdout)
    _u = data.get("usage") or {}
    input_tokens = int(_u.get("input_tokens") or data.get("input_tokens", 0) or 0)
    output_tokens = int(_u.get("output_tokens") or data.get("output_tokens", 0) or 0)
    return _parse_agent_response(data.get("result", ""), agent), input_tokens, output_tokens


def _call_agent_gemini(system_prompt: str, user_prompt: str, agent: str) -> tuple[dict | None, int, int]:
    """Call a Bear or Bull agent via Gemini Flash-Lite API.

    Synchronous — intended to be wrapped in asyncio.to_thread() by the caller.

    Args:
        system_prompt: Bear or Bull system prompt string.
        user_prompt: Market context and news summary.
        agent: "bear" or "bull" — used in response parsing.

    Returns:
        Tuple of (parsed_response_dict_or_None, input_tokens, output_tokens).
        Returns (None, in_tok, out_tok) on any Gemini failure or parse error.
    """
    from scout.llm.gemini_client import call_gemini_json
    full_prompt = system_prompt + "\n\n" + user_prompt
    gem_result = call_gemini_json(full_prompt)
    if not gem_result.success or gem_result.parsed_json is None:
        return (None, gem_result.input_tokens, gem_result.output_tokens)
    try:
        parsed = _parse_agent_response(gem_result.text, agent)
        return (parsed, gem_result.input_tokens, gem_result.output_tokens)
    except ValueError:
        return (None, gem_result.input_tokens, gem_result.output_tokens)


def _call_agent_dispatch(
    system_prompt: str,
    user_prompt: str,
    agent: str,
    provider: str,
) -> tuple[dict, int, int, str]:
    """Dispatch Bear or Bull agent call to the configured provider.

    Tries Gemini first when provider='gemini-flash-lite', falls back to
    Claude CLI on failure. Always uses Claude CLI when provider='claude'.

    Args:
        system_prompt: Bear or Bull system prompt string.
        user_prompt: Market context and news summary.
        agent: "bear" or "bull".
        provider: "gemini-flash-lite" or "claude".

    Returns:
        Tuple of (parsed_response_dict, input_tokens, output_tokens, provider_tag).

    Raises:
        ValueError: If Claude CLI fails (propagated from _call_agent_claude_cli).
    """
    if provider == "gemini-flash-lite":
        result_dict, in_tok, out_tok = _call_agent_gemini(system_prompt, user_prompt, agent)
        if result_dict is None:
            logger.warning("Gemini failed for %s agent, falling back to Claude CLI", agent)
            result_dict, in_tok, out_tok = _call_agent_claude_cli(system_prompt, user_prompt, agent)
            return (result_dict, in_tok, out_tok, "gemini-flash-lite->claude-fallback")
        return (result_dict, in_tok, out_tok, "gemini-flash-lite")
    else:
        result_dict, in_tok, out_tok = _call_agent_claude_cli(system_prompt, user_prompt, agent)
        return (result_dict, in_tok, out_tok, "claude")


# ---------------------------------------------------------------------------
# reeval_on_news — async orchestrator
# ---------------------------------------------------------------------------


async def reeval_on_news(
    trade: "PaperTradeLogRow",
    news_summary: str,
    whale_signal: "WhaleSignalResult | None" = None,
) -> ReEvalResult:
    """Run Bear/Bull mini-debate and synthesize HOLD/ADD/EXIT action for a paper trade.

    Dispatches Bear and Bull agents to the configured LLM provider (SCOUT_NEWS_LLM).
    Calls both agents in parallel via asyncio.gather(), then synthesizes a delta_pp
    from their probability estimates.

    Args:
        trade: PaperTradeLogRow with condition_id, market_question, side,
               fair_value_phase1, market_price_at_signal, current_price.
        news_summary: Plain-English news summary from NewsCheckResult.summary.
        whale_signal: Optional WhaleSignalResult to inject whale context into
                      the Bear/Bull user prompt. When None, no whale section
                      is added (backwards compatible).

    Returns:
        Populated ReEvalResult with action, reasoning, bear/bull arguments, and llm_provider.
    """
    from scout.config import get_settings
    provider = get_settings().scout_news_llm

    current_price = trade.current_price or trade.market_price_at_signal
    current_price_pct = (current_price * 100) if current_price is not None else 0.0
    original_pct = trade.fair_value_phase1 * 100 if trade.fair_value_phase1 is not None else 0.0

    user_prompt = (
        f"Market Question: {trade.market_question}\n"
        f"Trader's Position: {trade.side}\n"
        f"Original Fair Value: {original_pct:.1f}% YES\n"
        f"Current Market Price: {current_price_pct:.1f}% YES\n"
        f"News Summary: {news_summary}\n"
    )

    if whale_signal is not None:
        user_prompt += (
            f"\nWhale Signal (last {whale_signal.lookback_hours}h):\n"
            f"  Direction: {whale_signal.direction or 'None (no alignment)'}\n"
            f"  YES whale wallets: {whale_signal.yes_whale_count}\n"
            f"  NO whale wallets: {whale_signal.no_whale_count}\n"
            f"  Total volume: ${whale_signal.total_volume_usd:,.0f}\n"
            f"  Aligned: {'Yes' if whale_signal.aligned else 'No'}\n"
        )

    user_prompt += "\nRe-evaluate whether this news materially changes the position outlook."

    (bear_result, bear_in, bear_out, bear_prov), (bull_result, bull_in, bull_out, bull_prov) = await asyncio.gather(
        asyncio.to_thread(_call_agent_dispatch, BEAR_SYSTEM_PROMPT, user_prompt, "bear", provider),
        asyncio.to_thread(_call_agent_dispatch, BULL_SYSTEM_PROMPT, user_prompt, "bull", provider),
    )

    # Determine final provider tag (bear and bull should be same, but handle edge case)
    llm_provider_tag = bear_prov if bear_prov == bull_prov else f"{bear_prov}/{bull_prov}"

    bear_prob = bear_result["estimated_yes_prob"]
    bull_prob = bull_result["estimated_yes_prob"]

    # Synthesize: average the two probability estimates
    updated_fair_value = (bear_prob + bull_prob) / 2.0

    # delta_pp: positive = YES more likely (upward shift)
    original_fair_value = trade.fair_value_phase1 or 0.0
    delta_pp = (updated_fair_value - original_fair_value) * 100

    # Current spread: updated_fair_value - current market price
    spread = (updated_fair_value - current_price) if current_price is not None else None

    action, exit_reason = _compute_action(delta_pp, trade.side, spread)

    reasoning = (
        f"Bear estimate: {bear_prob * 100:.1f}% YES. "
        f"Bull estimate: {bull_prob * 100:.1f}% YES. "
        f"Synthesized fair value: {updated_fair_value * 100:.1f}% YES "
        f"(delta: {delta_pp:+.1f}pp from original {original_fair_value * 100:.1f}%). "
        f"Action: {action}."
    )

    return ReEvalResult(
        condition_id=trade.condition_id,
        market_question=trade.market_question,
        side=trade.side,
        original_fair_value=original_fair_value,
        updated_fair_value=updated_fair_value,
        delta_pp=delta_pp,
        action=action,
        reasoning=reasoning,
        news_summary=news_summary,
        bear_argument=bear_result.get("failure_argument", ""),
        bull_argument=bull_result.get("success_argument", ""),
        bear_prob=bear_prob,
        bull_prob=bull_prob,
        exit_reason=exit_reason,
        checked_at=datetime.now(timezone.utc),
        bear_input_tokens=bear_in,
        bear_output_tokens=bear_out,
        bull_input_tokens=bull_in,
        bull_output_tokens=bull_out,
        llm_provider=llm_provider_tag,
    )


# ---------------------------------------------------------------------------
# execute_reeval_action — DB writes for ADD and EXIT actions
# ---------------------------------------------------------------------------


async def execute_reeval_action(
    result: ReEvalResult,
    session: Session,
) -> None:
    """Execute the action prescribed by a ReEvalResult: ADD or EXIT.

    HOLD: no DB writes.
    ADD: insert a new PaperTradeLogRow at the current market price, same side as original.
    EXIT: mark the existing open trade as early_exit, set exit_reason, compute realized P&L.

    Args:
        result: ReEvalResult from reeval_on_news().
        session: SQLAlchemy Session (caller commits).
    """
    from scout.paper_trader import BANKROLL  # noqa: PLC0415

    if result.action == "HOLD":
        logger.info(
            "execute_reeval_action: HOLD — no DB writes for %s", result.condition_id
        )
        return

    # Find the open trade
    existing = (
        session.query(PaperTradeLogRow)
        .filter(
            PaperTradeLogRow.condition_id == result.condition_id,
            PaperTradeLogRow.actual_outcome.is_(None),
        )
        .first()
    )

    if result.action == "ADD":
        if existing is None:
            logger.warning(
                "execute_reeval_action: ADD but no open trade found for %s",
                result.condition_id,
            )
            return
        # Current price: use current_price from existing row, fall back to market_price_at_signal
        entry_price = existing.current_price or existing.market_price_at_signal
        # Stake: quarter-Kelly on updated edge
        updated_edge = result.updated_fair_value - entry_price
        raw_stake = BANKROLL * 0.25 * abs(updated_edge)
        stake = min(raw_stake, BANKROLL * 0.05)
        new_trade = PaperTradeLogRow(
            condition_id=result.condition_id,
            market_question=result.market_question,
            side=result.side,
            market_price_at_signal=entry_price,
            fair_value_phase1=result.updated_fair_value,
            calibrated_prob_phase2=result.updated_fair_value,  # no Calibrator in mini-debate
            confidence="MEDIUM",                               # mini-debate has no confidence tier
            recommendation=f"BUY_{result.side}",
            edge=updated_edge,
            quarter_kelly_stake=stake,
            domain_label=existing.domain_label,
            resolution_date=existing.resolution_date,
        )
        session.add(new_trade)
        session.flush()
        logger.info(
            "execute_reeval_action: ADD new paper trade for %s @ %.3f",
            result.condition_id,
            entry_price,
        )

    elif result.action == "EXIT":
        if existing is None:
            logger.warning(
                "execute_reeval_action: EXIT but no open trade found for %s",
                result.condition_id,
            )
            return
        exit_price = existing.current_price or existing.market_price_at_signal
        entry_price = existing.market_price_at_signal
        stake = existing.quarter_kelly_stake
        # P&L: computed from price movement relative to entry
        # YES position: profit when price rises
        # NO position: profit when price falls (negated price movement)
        if existing.side == "YES":
            pnl = stake * (exit_price / entry_price - 1.0)
        else:
            pnl = stake * (1.0 - exit_price / entry_price)

        existing.early_exit = True
        existing.exit_reason = result.exit_reason or "news_stop_loss"
        existing.exit_price = exit_price
        existing.actual_outcome = (
            existing.side if pnl >= 0 else ("NO" if existing.side == "YES" else "YES")
        )
        existing.pnl = pnl
        existing.resolved_at = datetime.now(timezone.utc)
        logger.info(
            "execute_reeval_action: EXIT %s @ %.3f, pnl=$%.2f, reason=%s",
            result.condition_id,
            exit_price,
            pnl,
            existing.exit_reason,
        )
