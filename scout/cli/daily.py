"""Async daily pipeline orchestrator.

Runs all four pipeline stages in sequence with continue-on-failure semantics:
  Stage 1 — Scan (Gamma API fetch + persist)
  Stage 2 — Analyze and Trade (Claude analysis + paper trades)
  Stage 3 — Portfolio Update (mark-to-market, resolution, snapshot)
  Stage 4 — Notify stub (Telegram, Phase 5)

Never calls asyncio.run() — that belongs to the Click command in bridge.py.
"""

from __future__ import annotations

import logging
import uuid

from sqlalchemy.orm import Session

from scout.clients.clob import ClobClient
from scout.clients.gamma import GammaClient
from scout.config import RulesConfig, Settings
from scout.db.engine import get_session
from scout.db.models import MarketRow, MarketSnapshotRow, PortfolioSnapshotRow, RecommendationRow
from scout.models import Market
from scout.notifications.telegram import TelegramNotifier
from scout.trading.calibration import CalibrationTracker
from scout.trading.executor import PaperTradeExecutor
from scout.cli.bridge import deactivate_expired_markets
from scout.trading.portfolio import PortfolioManager

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Module-level helpers (importable by bridge.py)
# ---------------------------------------------------------------------------


def _get_current_balance(session: Session) -> float:
    """Read current portfolio balance from the latest PortfolioSnapshotRow.

    Returns 200.0 (default starting balance) if no snapshots exist yet.

    Args:
        session: SQLAlchemy Session for DB queries.

    Returns:
        Balance in USD.
    """
    latest = (
        session.query(PortfolioSnapshotRow)
        .order_by(PortfolioSnapshotRow.snapshot_at.desc())
        .first()
    )
    if latest is not None:
        return latest.balance
    return 200.0


def _persist_markets(session: Session, markets: list[Market]) -> int:
    """Upsert Market pydantic objects into MarketRow + create MarketSnapshotRow.

    For each Market:
    - Upserts into markets table (merge on condition_id PK)
    - Creates a MarketSnapshotRow with prices from tokens[0] (YES) and tokens[1] (NO)

    This populates the DB so run_analysis() can read candidates via
    get_candidates_from_db.

    Args:
        session: SQLAlchemy Session for DB writes.
        markets: List of Market pydantic objects from GammaClient.

    Returns:
        Count of markets persisted.
    """
    count = 0
    for market in markets:
        # Upsert MarketRow (merge on PK)
        existing = session.get(MarketRow, market.condition_id)
        if existing is not None:
            existing.question = market.question
            existing.description = market.description
            existing.category = market.category
            existing.slug = market.slug
            existing.volume_24h = market.volume_24h
            existing.liquidity = market.liquidity
            existing.end_date = market.end_date.replace(tzinfo=None)
            existing.active = market.active
        else:
            row = MarketRow(
                condition_id=market.condition_id,
                question=market.question,
                description=market.description,
                category=market.category,
                slug=market.slug,
                volume_24h=market.volume_24h,
                liquidity=market.liquidity,
                end_date=market.end_date.replace(tzinfo=None),
                active=market.active,
            )
            session.add(row)

        # Create snapshot with prices from tokens
        tokens = market.tokens
        yes_price = tokens[0].price if len(tokens) > 0 else 0.0
        no_price = tokens[1].price if len(tokens) > 1 else 0.0

        snapshot = MarketSnapshotRow(
            condition_id=market.condition_id,
            yes_price=yes_price,
            no_price=no_price,
            volume_24h=market.volume_24h,
            liquidity=market.liquidity,
        )
        session.add(snapshot)
        count += 1

    session.commit()
    logger.info("Persisted %d markets to DB", count)
    return count


async def _send_notifications(stats: dict) -> None:
    """Send daily summary notifications via Telegram.

    Instantiates TelegramNotifier and calls send_daily_digest with enriched stats.
    Skips silently when Telegram is not configured (empty token or chat_id).

    Args:
        stats: Daily run statistics dict, including open_positions, roi, win_rate,
               balance, day_pnl, trades, scanned, recommendations, errors.
    """
    settings = Settings()
    if not settings.telegram_bot_token or not settings.telegram_chat_id:
        logger.debug("Notifications skipped: Telegram not configured")
        return
    notifier = TelegramNotifier(settings.telegram_bot_token, settings.telegram_chat_id)
    try:
        success = await notifier.send_daily_digest(stats)
        if success:
            logger.info("Daily digest sent via Telegram")
        else:
            logger.warning("Daily digest failed to send")
    finally:
        await notifier.close()


# ---------------------------------------------------------------------------
# Main async orchestrator
# ---------------------------------------------------------------------------


async def run_daily_async() -> dict:
    """Run the full daily pipeline with continue-on-failure semantics.

    Stages:
        1. Scan: fetch + filter markets from Gamma API, persist to DB
        2. Analyze and Trade: run analysis pipeline, execute paper trades
        3. Portfolio Update: mark-to-market, check resolutions, snapshot
        4. Notify: send summary notifications (stub)

    A failure in Stage 1 or 2 does not prevent Stage 3 from running.
    All errors are logged and counted in the stats dict.

    Returns:
        Stats dict with keys: scanned, filtered, recommendations, trades,
        positions_updated, resolved, balance, day_pnl, errors.
    """
    # Deferred imports to avoid circular dependency issues
    from scout.analysis.pipeline import run_analysis

    stats: dict = {
        "scanned": 0,
        "filtered": 0,
        "recommendations": 0,
        "trades": 0,
        "positions_updated": 0,
        "resolved": 0,
        "balance": 200.0,
        "day_pnl": 0.0,
        "errors": 0,
        "usage": {},
    }

    config = RulesConfig()
    session = get_session()
    gamma_client = GammaClient()
    clob_client = ClobClient()

    # Capture previous snapshot for day_pnl calculation
    prev_snapshot = (
        session.query(PortfolioSnapshotRow)
        .order_by(PortfolioSnapshotRow.snapshot_at.desc())
        .first()
    )
    prev_realized_pnl = prev_snapshot.realized_pnl if prev_snapshot is not None else 0.0

    balance = _get_current_balance(session)

    try:
        # ----------------------------------------------------------------
        # Stage 1: Scan
        # ----------------------------------------------------------------
        try:
            all_markets = await gamma_client.fetch_active_markets_via_events()
            filtered_markets = GammaClient.filter_markets(all_markets, config)

            stats["scanned"] = len(all_markets)
            stats["filtered"] = len(all_markets) - len(filtered_markets)

            _persist_markets(session, filtered_markets)
            logger.info(
                "Stage 1 complete: %d scanned, %d filtered, %d persisted",
                stats["scanned"],
                stats["filtered"],
                len(filtered_markets),
            )
        except Exception as exc:  # noqa: BLE001
            logger.error("Stage 1 (Scan) failed: %s", exc)
            stats["errors"] += 1

        # ----------------------------------------------------------------
        # Stage 2: Analyze and Trade
        # ----------------------------------------------------------------
        try:
            daily_run_id = str(uuid.uuid4())
            recommendations, _all_analyzed, usage_summary = await run_analysis(config=config, balance=balance)
            stats["recommendations"] = len(recommendations)
            stats["usage"] = usage_summary

            # Log v1 token usage (non-fatal)
            try:
                from scout.db.queries import log_token_usage  # noqa: PLC0415

                t1 = usage_summary.get("tier1", {})
                t2 = usage_summary.get("tier2", {})
                log_token_usage(
                    session=session,
                    run_id=daily_run_id,
                    pipeline="v1",
                    agents=[
                        ("tier1", int(t1.get("input_tokens", 0)), int(t1.get("output_tokens", 0))),
                        ("tier2", int(t2.get("input_tokens", 0)), int(t2.get("output_tokens", 0))),
                    ],
                    markets_analyzed=len(_all_analyzed),
                )
                session.commit()
                logger.debug("V1 token usage logged for run %s", daily_run_id)
            except Exception as tu_exc:  # noqa: BLE001
                logger.warning("V1 token usage logging failed: %s", tu_exc)

            if recommendations:
                # Build (rec_dict, rec_id) pairs for active recommendations
                rec_pairs: list[tuple[dict, int]] = []
                for rec in recommendations:
                    condition_id = rec.get("condition_id")
                    rec_row = (
                        session.query(RecommendationRow)
                        .filter_by(condition_id=condition_id, status="active")
                        .first()
                    )
                    if rec_row is not None:
                        rec_pairs.append((rec, rec_row.id))

                if rec_pairs:
                    executor = PaperTradeExecutor(session, starting_balance=balance)
                    trades = executor.execute_trades(rec_pairs)
                    stats["trades"] = len(trades)
                    balance = executor.get_balance()

                    # Send recommendation alerts (fire-and-forget, errors logged not raised)
                    settings = Settings()
                    if settings.telegram_bot_token and settings.telegram_chat_id and trades:
                        notifier = TelegramNotifier(
                            settings.telegram_bot_token, settings.telegram_chat_id
                        )
                        try:
                            for rec_dict, _rec_id in rec_pairs[: len(trades)]:
                                market_row = session.get(MarketRow, rec_dict["condition_id"])
                                question = (
                                    market_row.question
                                    if market_row
                                    else rec_dict["condition_id"]
                                )
                                await notifier.send_recommendation(
                                    market_question=question,
                                    side=rec_dict["side"],
                                    entry_price=rec_dict["market_price"],
                                    edge=rec_dict["edge"],
                                    position_size=rec_dict.get("position_size_usd", 0.0),
                                )
                        except Exception as exc:  # noqa: BLE001
                            logger.warning("Recommendation alert failed: %s", exc)
                        finally:
                            await notifier.close()

            logger.info(
                "Stage 2 complete: %d recommendations, %d trades",
                stats["recommendations"],
                stats["trades"],
            )
        except Exception as exc:  # noqa: BLE001
            logger.error("Stage 2 (Analyze and Trade) failed: %s", exc)
            stats["errors"] += 1

        # ----------------------------------------------------------------
        # Stage 3: Portfolio Update
        # ----------------------------------------------------------------
        try:
            deactivated = deactivate_expired_markets(session)
            stats["deactivated"] = deactivated

            calibration_tracker = CalibrationTracker(session)
            portfolio_manager = PortfolioManager(
                session=session,
                calibration_tracker=calibration_tracker,
                balance=balance,
                starting_balance=200.0,
            )

            # Price fetcher: ClobClient.get_midpoint wrapping condition_id lookup
            # Open positions store condition_id; get YES token from MarketRow
            async def price_fetcher(condition_id: str) -> float:
                market_row = session.get(MarketRow, condition_id)
                if market_row is None:
                    logger.warning(
                        "No market row found for %s; returning 0.5", condition_id
                    )
                    return 0.5
                # Fetch latest snapshot for token_id
                snapshot = (
                    session.query(MarketSnapshotRow)
                    .filter_by(condition_id=condition_id)
                    .order_by(MarketSnapshotRow.scanned_at.desc())
                    .first()
                )
                if snapshot is not None:
                    return snapshot.yes_price
                return 0.5

            positions_updated = await portfolio_manager.mark_to_market(price_fetcher)
            stats["positions_updated"] = positions_updated

            resolved_list = await portfolio_manager.check_resolutions(gamma_client)
            stats["resolved"] = len(resolved_list)

            final_snapshot = portfolio_manager.take_snapshot()
            stats["balance"] = final_snapshot.balance

            # Day P&L = change in realized P&L since last snapshot
            stats["day_pnl"] = final_snapshot.realized_pnl - prev_realized_pnl

            # Enrich stats with snapshot fields for Telegram daily digest
            stats["open_positions"] = final_snapshot.open_positions
            stats["roi"] = final_snapshot.roi
            stats["win_rate"] = final_snapshot.win_rate

            logger.info(
                "Stage 3 complete: %d positions updated, %d resolved, balance=%.2f",
                positions_updated,
                len(resolved_list),
                final_snapshot.balance,
            )
        except Exception as exc:  # noqa: BLE001
            logger.error("Stage 3 (Portfolio Update) failed: %s", exc)
            stats["errors"] += 1
            stats["balance"] = balance
            stats["open_positions"] = 0
            stats["roi"] = 0.0
            stats["win_rate"] = 0.0

        # ----------------------------------------------------------------
        # Stage 4: Notify
        # ----------------------------------------------------------------
        try:
            await _send_notifications(stats)
        except Exception as exc:  # noqa: BLE001
            logger.error("Stage 4 (Notify) failed: %s", exc)
            stats["errors"] += 1

    finally:
        await gamma_client.close()
        await clob_client.close()
        session.close()

    return stats
