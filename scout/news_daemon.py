"""News daemon — APScheduler blocking daemon for automated news-check + reeval pipeline.

Fires every 15 minutes during trading hours (08:00–22:00 local time).
Outside those hours the daemon stays alive but skips the job body.

Entry point: run_daemon()
"""

import asyncio
import logging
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
    """Async body: check all open trades, reeval material ones."""
    from scout.news_checker import check_all_open_trades  # noqa: PLC0415
    from scout.news_reeval import reeval_on_news, execute_reeval_action  # noqa: PLC0415
    from scout.notifications.telegram import TelegramNotifier  # noqa: PLC0415
    from scout.paper_trader import get_pending_trades  # noqa: PLC0415

    with get_session() as session:
        now_str = datetime.now().strftime("%H:%M:%S")
        results = await check_all_open_trades(session)
        material = [r for r in results if r.is_material]
        logger.info("[%s] Checked %d trade(s) — %d material", now_str, len(results), len(material))

        for news_result in material:
            # Look up the trade row for reeval
            trades = get_pending_trades(session)
            trade = next((t for t in trades if t.condition_id == news_result.condition_id), None)
            if trade is None:
                logger.warning("Trade %s not found — skipping reeval", news_result.condition_id)
                continue

            try:
                reeval_result = await reeval_on_news(trade, news_result.summary)
                logger.info(
                    "  [%s] action=%s delta=%.1fpp",
                    trade.condition_id[:12],
                    reeval_result.action,
                    reeval_result.delta_pp,
                )
                await execute_reeval_action(session, reeval_result)
                notifier = TelegramNotifier()
                await notifier.send_news_action_alert(reeval_result)
            except Exception as exc:
                logger.error("Reeval failed for %s: %s", news_result.condition_id, exc)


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
