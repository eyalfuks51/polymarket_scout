"""Paper trading logger for v2.0 BUY signals.

Tracks hypothetical trades so the user can evaluate system performance before
committing real money. All trades are logged automatically from scan_markets
when a BUY_YES or BUY_NO recommendation is produced.

Usage:
    from scout.paper_trader import log_buy_signal, get_pending_trades, get_results_summary

    # Auto-called by pipeline (non-fatal):
    row = log_buy_signal(session, report)

    # CLI queries:
    pending = get_pending_trades(session)
    summary = get_results_summary(session)
    count = await resolve_trades(session)
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy.orm import Session

from scout.db.models import PaperTradeLogRow, PortfolioSnapshotRow
from scout.domain_registry import get_domain_profile

if TYPE_CHECKING:
    from scout.pipeline import AnalysisReport

logger = logging.getLogger("scout.paper_trader")

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

BANKROLL: float = 1000.0  # Hypothetical paper trading bankroll (USD)
MAX_POSITION_PCT: float = 0.05  # Maximum 5% of bankroll per trade
MAX_OPEN_POSITIONS: int = 20  # Maximum concurrent open paper trades
MAX_EDGE_PP: float = 0.30  # Edges above this are likely calibration errors


# ---------------------------------------------------------------------------
# Public functions
# ---------------------------------------------------------------------------


def log_buy_signal(session: Session, report: "AnalysisReport") -> PaperTradeLogRow | None:
    """Log a BUY_YES or BUY_NO signal as a paper trade.

    Extracts all relevant fields from the AnalysisReport, computes a
    quarter-Kelly stake, and inserts a new PaperTradeLogRow.

    Returns None (without inserting) if the MAX_OPEN_POSITIONS cap is reached.

    Args:
        session: SQLAlchemy session (caller is responsible for commit).
        report: Full AnalysisReport with market_data, fv_result, debate_result populated.

    Returns:
        The newly created (flushed but not committed) PaperTradeLogRow,
        or None if the open position cap is reached.

    Raises:
        ValueError: If fv_result or debate_result is missing from report.
    """
    market = report.market_data
    fv = report.fv_result
    debate = report.debate_result

    if fv is None:
        raise ValueError(
            f"log_buy_signal: fv_result is None for {market.condition_id}"
        )
    if debate is None:
        raise ValueError(
            f"log_buy_signal: debate_result is None for {market.condition_id}"
        )

    # Duplicate guard: skip if an open trade already exists for this condition_id
    existing = (
        session.query(PaperTradeLogRow)
        .filter(
            PaperTradeLogRow.condition_id == market.condition_id,
            PaperTradeLogRow.resolved_at.is_(None),
        )
        .first()
    )
    if existing is not None:
        logger.warning(
            "Open paper trade already exists for %s — skipping duplicate",
            market.condition_id,
        )
        return None

    # Edge cap: skip trades with suspiciously large edges
    if abs(fv.edge) > MAX_EDGE_PP:
        logger.warning(
            "Suspicious edge %.1f%% for %s — likely calibration error, skipping",
            fv.edge * 100,
            market.condition_id,
        )
        return None

    # Cap open positions
    open_count = (
        session.query(PaperTradeLogRow)
        .filter(PaperTradeLogRow.resolved_at.is_(None))
        .count()
    )
    if open_count >= MAX_OPEN_POSITIONS:
        logger.warning(
            "Max open positions (%d) reached, skipping trade for %s",
            MAX_OPEN_POSITIONS,
            market.condition_id,
        )
        return None

    # Side mapping
    recommendation = debate.recommendation
    if recommendation == "BUY_YES":
        side = "YES"
    elif recommendation == "BUY_NO":
        side = "NO"
    else:
        raise ValueError(
            f"log_buy_signal: recommendation must be BUY_YES or BUY_NO, got {recommendation!r}"
        )

    # Quarter-Kelly stake: bankroll * 0.25 * abs(edge), capped at MAX_POSITION_PCT
    raw_stake = BANKROLL * 0.25 * abs(fv.edge)
    cap = BANKROLL * MAX_POSITION_PCT
    quarter_kelly_stake = min(raw_stake, cap)

    # Domain label from registry (falls back to "General" for unknown categories)
    domain_label = get_domain_profile(market.category or "").display_name

    row = PaperTradeLogRow(
        condition_id=market.condition_id,
        market_question=market.question,
        side=side,
        market_price_at_signal=market.market_price,
        fair_value_phase1=fv.fair_value,
        calibrated_prob_phase2=debate.calibrated_prob,
        confidence=debate.confidence,
        recommendation=recommendation,
        edge=fv.edge,
        quarter_kelly_stake=quarter_kelly_stake,
        domain_label=domain_label,
        resolution_date=market.end_date,
        actual_outcome=None,
        pnl=None,
        resolved_at=None,
        context_llm_provider=report.context.llm_provider if report.context is not None else None,
    )

    session.add(row)
    session.flush()

    logger.info(
        "Logged paper trade: %s %s @ %.2f (edge=%.3f, stake=$%.2f)",
        recommendation,
        market.condition_id,
        market.market_price,
        fv.edge,
        quarter_kelly_stake,
    )

    return row


def get_pending_trades(session: Session) -> list[PaperTradeLogRow]:
    """Return all unresolved paper trades, ordered newest first.

    Args:
        session: SQLAlchemy session.

    Returns:
        List of PaperTradeLogRow where actual_outcome is NULL,
        ordered by logged_at descending.
    """
    return (
        session.query(PaperTradeLogRow)
        .filter(PaperTradeLogRow.actual_outcome.is_(None))
        .order_by(PaperTradeLogRow.logged_at.desc())
        .all()
    )


def get_results_summary(session: Session) -> dict:
    """Return resolved paper trades with computed P&L and aggregate stats.

    P&L calculation (binary market model):
        Win (side matches actual_outcome): pnl = stake * (1.0 / entry_price - 1.0)
        Loss (side does not match):       pnl = -stake

    Args:
        session: SQLAlchemy session.

    Returns:
        Dict with keys:
            trades: list[dict] — one dict per resolved trade with all fields + pnl
            total_pnl: float
            wins: int
            losses: int
            win_rate: float (0.0 if no resolved trades)
    """
    resolved = (
        session.query(PaperTradeLogRow)
        .filter(PaperTradeLogRow.actual_outcome.isnot(None))
        .order_by(PaperTradeLogRow.logged_at.desc())
        .all()
    )

    if not resolved:
        return {
            "trades": [],
            "total_pnl": 0.0,
            "wins": 0,
            "losses": 0,
            "win_rate": 0.0,
        }

    trade_dicts = []
    total_pnl = 0.0
    wins = 0
    losses = 0

    for row in resolved:
        entry_price = row.market_price_at_signal
        stake = row.quarter_kelly_stake

        # Win: side matches actual_outcome (both "YES" or both "NO")
        if row.side == row.actual_outcome:
            pnl = stake * (1.0 / entry_price - 1.0)
            wins += 1
        else:
            pnl = -stake
            losses += 1

        total_pnl += pnl

        trade_dicts.append(
            {
                "id": row.id,
                "condition_id": row.condition_id,
                "market_question": row.market_question,
                "side": row.side,
                "market_price_at_signal": entry_price,
                "fair_value_phase1": row.fair_value_phase1,
                "calibrated_prob_phase2": row.calibrated_prob_phase2,
                "confidence": row.confidence,
                "recommendation": row.recommendation,
                "edge": row.edge,
                "quarter_kelly_stake": stake,
                "actual_outcome": row.actual_outcome,
                "pnl": pnl,
                "logged_at": row.logged_at,
                "resolved_at": row.resolved_at,
            }
        )

    win_rate = wins / len(resolved)

    return {
        "trades": trade_dicts,
        "total_pnl": total_pnl,
        "wins": wins,
        "losses": losses,
        "win_rate": win_rate,
    }


async def run_mtm(session: Session) -> dict:
    """Mark-to-market all open paper trades: fetch live CLOB prices, update unrealized P&L,
    settle resolved markets, and record a portfolio snapshot.

    Steps:
      1. Fetch all open trades (actual_outcome IS NULL).
      2. For each, fetch the YES-side CLOB midpoint via GammaClient + ClobClient.
      3. Update current_price and unrealized_pnl on the trade row.
      4. Commit price updates, then run resolve_trades() to settle any resolved markets.
      5. Record a PortfolioSnapshotRow with balance, P&L, ROI, and win rate.

    Args:
        session: SQLAlchemy session.

    Returns:
        Dict with keys: prices_updated, settled, balance, unrealized_pnl,
        realized_pnl, win_rate, open_count.
    """
    from scout.clients.clob import ClobClient
    from scout.clients.gamma import GammaClient

    open_trades = get_pending_trades(session)
    if not open_trades:
        logger.info("run_mtm: no open trades — recording snapshot with zeroed values")
        resolved_trades = (
            session.query(PaperTradeLogRow)
            .filter(PaperTradeLogRow.actual_outcome.isnot(None))
            .all()
        )
        total_realized = sum(t.pnl or 0.0 for t in resolved_trades)
        wins = sum(1 for t in resolved_trades if (t.pnl or 0.0) > 0)
        win_rate = wins / len(resolved_trades) if resolved_trades else 0.0
        balance = BANKROLL + total_realized
        roi = total_realized / BANKROLL
        snapshot = PortfolioSnapshotRow(
            balance=balance,
            unrealized_pnl=0.0,
            realized_pnl=total_realized,
            roi=roi,
            win_rate=win_rate,
            open_positions=0,
        )
        session.add(snapshot)
        session.commit()
        return {
            "prices_updated": 0,
            "settled": 0,
            "balance": balance,
            "unrealized_pnl": 0.0,
            "realized_pnl": total_realized,
            "win_rate": win_rate,
            "open_count": 0,
        }

    prices_updated = 0
    gamma = GammaClient()
    clob = ClobClient()
    try:
        for trade in open_trades:
            try:
                market = await gamma.fetch_market_by_condition(trade.condition_id)
            except Exception:
                logger.warning(
                    "run_mtm: error fetching market for condition_id=%s — skipping",
                    trade.condition_id,
                )
                continue

            if market is None:
                logger.warning(
                    "run_mtm: market not found for condition_id=%s — skipping "
                    "(market row may not be persisted; run `scout scan` to populate it)",
                    trade.condition_id,
                )
                continue

            if not market.tokens:
                logger.warning(
                    "run_mtm: market %s has no tokens — skipping",
                    trade.condition_id,
                )
                continue

            yes_token = next(
                (t for t in market.tokens if t.outcome.upper() == "YES"), None
            )
            if yes_token is None:
                logger.warning(
                    "run_mtm: no YES token for condition_id=%s — skipping",
                    trade.condition_id,
                )
                continue

            try:
                midpoint = await clob.get_midpoint(yes_token.token_id)
            except Exception:
                logger.warning(
                    "run_mtm: error fetching midpoint for token_id=%s — skipping",
                    yes_token.token_id,
                )
                continue

            # Unrealized P&L = (current_price - entry_price) * shares
            # where shares = stake / entry_price
            entry_price = trade.market_price_at_signal
            shares = trade.quarter_kelly_stake / entry_price
            if trade.side == "YES":
                unrealized_pnl = (midpoint - entry_price) * shares
            else:
                # For NO trades, profit when YES price drops
                unrealized_pnl = (entry_price - midpoint) * shares

            trade.current_price = midpoint
            trade.unrealized_pnl = unrealized_pnl
            prices_updated += 1

    finally:
        await gamma.close()
        await clob.close()

    session.commit()

    # Settle any resolved markets
    settled_count = await resolve_trades(session)

    # Compute portfolio snapshot from DB state after settlement
    open_trades_after = get_pending_trades(session)
    open_count = len(open_trades_after)
    total_unrealized = sum(t.unrealized_pnl or 0.0 for t in open_trades_after)

    resolved_trades = (
        session.query(PaperTradeLogRow)
        .filter(PaperTradeLogRow.actual_outcome.isnot(None))
        .all()
    )
    total_realized = sum(t.pnl or 0.0 for t in resolved_trades)
    wins = sum(1 for t in resolved_trades if (t.pnl or 0.0) > 0)
    win_rate = wins / len(resolved_trades) if resolved_trades else 0.0
    balance = BANKROLL + total_realized
    roi = total_realized / BANKROLL

    snapshot = PortfolioSnapshotRow(
        balance=balance,
        unrealized_pnl=total_unrealized,
        realized_pnl=total_realized,
        roi=roi,
        win_rate=win_rate,
        open_positions=open_count,
    )
    session.add(snapshot)
    session.commit()

    logger.info(
        "run_mtm complete: %d prices updated, %d settled, balance=$%.2f",
        prices_updated,
        settled_count,
        balance,
    )

    return {
        "prices_updated": prices_updated,
        "settled": settled_count,
        "balance": balance,
        "unrealized_pnl": total_unrealized,
        "realized_pnl": total_realized,
        "win_rate": win_rate,
        "open_count": open_count,
    }


async def resolve_trades(session: Session) -> int:
    """Check Polymarket for resolved markets and update paper trade outcomes.

    For each pending trade (actual_outcome IS NULL):
      1. Query Gamma API for market by condition_id
      2. If market is None (not found) — log warning, skip
      3. If market.active is True — not resolved yet, skip
      4. If market.winning_outcome is set:
         - Normalize winning_outcome: "Yes" -> "YES", "No" -> "NO"
         - Set actual_outcome on the PaperTradeLogRow
         - Compute pnl:
           Win (side == actual_outcome): pnl = stake * (1.0 / entry_price - 1.0)
           Loss: pnl = -stake
         - Set resolved_at = utcnow
      5. Commit after each successful resolution

    Returns:
        Count of newly resolved trades.

    Uses GammaClient (async) for API calls. Creates client once, closes after all checks.
    """
    # Import inside function to avoid circular imports (same pattern as pipeline.py)
    from scout.clients.gamma import GammaClient

    pending = get_pending_trades(session)
    if not pending:
        return 0

    resolved_count = 0

    client = GammaClient()
    try:
        for trade in pending:
            try:
                market = await client.fetch_market_by_condition(trade.condition_id)

                if market is None:
                    logger.warning(
                        "resolve_trades: market not found for condition_id=%s — skipping",
                        trade.condition_id,
                    )
                    continue

                if market.active:
                    logger.debug(
                        "resolve_trades: market %s still active — skipping",
                        trade.condition_id,
                    )
                    continue

                if market.winning_outcome is None:
                    logger.warning(
                        "resolve_trades: market %s inactive but no winning_outcome — skipping",
                        trade.condition_id,
                    )
                    continue

                # Normalize winning_outcome to uppercase ("Yes" -> "YES", "No" -> "NO")
                actual_outcome = market.winning_outcome.upper()

                # Compute P&L
                entry_price = trade.market_price_at_signal
                stake = trade.quarter_kelly_stake
                if trade.side == actual_outcome:
                    pnl = stake * (1.0 / entry_price - 1.0)
                else:
                    pnl = -stake

                trade.actual_outcome = actual_outcome
                trade.pnl = pnl
                trade.resolved_at = datetime.now(timezone.utc)

                session.commit()
                resolved_count += 1

                logger.info(
                    "Resolved paper trade %s: %s -> %s, pnl=$%.2f",
                    trade.condition_id,
                    trade.side,
                    actual_outcome,
                    pnl,
                )

            except Exception:
                logger.exception(
                    "resolve_trades: unexpected error for condition_id=%s — skipping",
                    trade.condition_id,
                )
                continue
    finally:
        await client.close()

    return resolved_count
