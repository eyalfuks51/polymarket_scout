"""News daemon — APScheduler blocking daemon for automated news-check + reeval pipeline.

Fires every 15 minutes during trading hours (08:00–22:00 local time).
Outside those hours the daemon stays alive but skips the job body.

Entry point: run_daemon()
"""

import asyncio
import logging
import uuid
from datetime import datetime

from apscheduler.schedulers.blocking import BlockingScheduler

from scout.db.engine import get_session

logger = logging.getLogger(__name__)

TRADING_HOUR_START = 8   # 08:00 local (inclusive)
TRADING_HOUR_END = 22    # 22:00 local (exclusive)
HOURLY_SONNET_CAP = 20   # Sonnet calls per hour across all markets in the cycle


class BudgetExhausted(Exception):
    """Raised when the hourly Sonnet call budget is exhausted."""


class HourlyCostBudget:
    """Track Sonnet API calls within the current clock hour.

    Resets automatically when the hour changes. Thread-safe enough for
    single-threaded async usage (APScheduler fires one job at a time).

    Usage:
        budget = HourlyCostBudget(cap=HOURLY_SONNET_CAP)
        budget.charge(1)        # raises BudgetExhausted if over cap
    """

    def __init__(self, cap: int = HOURLY_SONNET_CAP) -> None:
        self._cap = cap
        self._count = 0
        self._hour = datetime.now().hour   # current clock hour when created

    def _reset_if_new_hour(self) -> None:
        current_hour = datetime.now().hour
        if current_hour != self._hour:
            self._count = 0
            self._hour = current_hour

    def charge(self, calls: int = 1) -> None:
        """Record `calls` Sonnet API calls. Raises BudgetExhausted if over cap."""
        self._reset_if_new_hour()
        self._count += calls
        if self._count > self._cap:
            raise BudgetExhausted(
                f"Hourly Sonnet cap of {self._cap} calls reached "
                f"({self._count} used). Skipping remaining markets."
            )

    @property
    def used(self) -> int:
        self._reset_if_new_hour()
        return self._count


# Shared across all cycles within the same daemon process
_budget = HourlyCostBudget(cap=HOURLY_SONNET_CAP)


def _is_trading_hours() -> bool:
    """Return True if current local time is within [08:00, 22:00)."""
    hour = datetime.now().hour
    return TRADING_HOUR_START <= hour < TRADING_HOUR_END


def _run_news_cycle() -> None:
    """Single news-check + reeval cycle. Called by APScheduler every 15 min."""
    if not _is_trading_hours():
        logger.info("Outside trading hours (%02d:xx) — skipping cycle", datetime.now().hour)
        return
    asyncio.run(_run_news_cycle_async())


async def _run_news_cycle_async() -> None:
    """Async body: check all open trades, reeval material ones.

    Enforces HOURLY_SONNET_CAP via the module-level _budget singleton.
    When the cap is hit mid-cycle, remaining markets are skipped and a
    warning is logged. The budget resets automatically on the next hour boundary.
    """
    from scout.news_checker import check_news_for_trade  # noqa: PLC0415
    from scout.news_reeval import reeval_on_news, execute_reeval_action  # noqa: PLC0415
    from scout.notifications.telegram import TelegramNotifier  # noqa: PLC0415
    from scout.paper_trader import get_pending_trades  # noqa: PLC0415

    with get_session() as session:
        trades = get_pending_trades(session)
        now_str = datetime.now().strftime("%H:%M:%S")
        logger.info("[%s] Starting news cycle — %d open trade(s)", now_str, len(trades))
        material_count = 0

        # Token accumulators for this cycle
        check_in = check_out = 0
        bear_in = bear_out = 0
        bull_in = bull_out = 0

        for i, trade in enumerate(trades):
            try:
                _budget.charge(1)                          # news check = 1 Sonnet call
                news_result = await check_news_for_trade(trade)
                check_in += news_result.input_tokens
                check_out += news_result.output_tokens

                if not news_result.is_material:
                    continue

                material_count += 1
                logger.info(
                    "  [%s] material — %s (%.1fpp %s)",
                    trade.condition_id[:12],
                    news_result.summary[:60],
                    news_result.estimated_shift_pp,
                    news_result.direction or "",
                )

                # Whale signal uses httpx (no Sonnet call) — no budget charge
                from scout.whale_signals import get_whale_signal_for_trade  # noqa: PLC0415
                whale_signal = await get_whale_signal_for_trade(trade.condition_id)
                logger.info(
                    "  [%s] whale — direction=%s yes=%d no=%d vol=$%.0f",
                    trade.condition_id[:12],
                    whale_signal.direction,
                    whale_signal.yes_whale_count,
                    whale_signal.no_whale_count,
                    whale_signal.total_volume_usd,
                )

                _budget.charge(2)                          # reeval Bear+Bull = 2 Sonnet calls
                reeval_result = await reeval_on_news(trade, news_result.summary, whale_signal=whale_signal)
                bear_in += reeval_result.bear_input_tokens
                bear_out += reeval_result.bear_output_tokens
                bull_in += reeval_result.bull_input_tokens
                bull_out += reeval_result.bull_output_tokens
                logger.info(
                    "  [%s] action=%s delta=%.1fpp",
                    trade.condition_id[:12],
                    reeval_result.action,
                    reeval_result.delta_pp,
                )
                await execute_reeval_action(session, reeval_result)
                notifier = TelegramNotifier()
                await notifier.send_news_action_alert(reeval_result)

            except BudgetExhausted as exc:
                skipped = len(trades) - i
                logger.warning(
                    "COST CAP: %s — %d market(s) skipped this cycle.", exc, skipped
                )
                break
            except Exception as exc:
                logger.error("Error processing trade %s: %s", trade.condition_id, exc)

        logger.info("[%s] Cycle complete — %d material event(s) processed", now_str, material_count)

        # Log token usage for this cycle (non-fatal)
        try:
            from scout.db.queries import log_token_usage  # noqa: PLC0415
            cycle_run_id = str(uuid.uuid4())
            log_token_usage(
                session=session,
                run_id=cycle_run_id,
                pipeline="news",
                agents=[
                    ("news_check", check_in, check_out),
                    ("news_bear", bear_in, bear_out),
                    ("news_bull", bull_in, bull_out),
                ],
                markets_analyzed=len(trades),
            )
            session.commit()
        except Exception as tu_exc:  # noqa: BLE001
            logger.warning("Token usage logging failed: %s", tu_exc)


def run_daemon() -> None:
    """Start the APScheduler blocking daemon.

    Runs _run_news_cycle immediately on startup, then every 15 minutes.
    Exits cleanly on KeyboardInterrupt (Ctrl-C) or SIGTERM.
    """
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    logger.info(
        "News daemon starting — trading hours %02d:00–%02d:00",
        TRADING_HOUR_START,
        TRADING_HOUR_END,
    )
    from scout.config import get_settings as _get_settings  # noqa: PLC0415
    _s = _get_settings()
    logger.info("news-daemon starting with llm_provider=%s", _s.scout_news_llm)

    scheduler = BlockingScheduler()
    scheduler.add_job(_run_news_cycle, "interval", minutes=15, id="news_cycle")

    try:
        # Fire once immediately on startup, then scheduler takes over
        _run_news_cycle()
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("News daemon stopped cleanly.")
    finally:
        if scheduler.running:
            scheduler.shutdown(wait=False)
