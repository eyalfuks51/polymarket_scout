"""Portfolio manager: mark-to-market, settlement, snapshots, and resolution checking.

Closes the paper-trading feedback loop by refreshing open position values,
detecting resolved markets, closing positions with realized P&L, and
snapshotting the full portfolio state for time-series analysis.
"""

from __future__ import annotations

import datetime
import logging
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING

from sqlalchemy.orm import Session

from scout.db.models import PortfolioSnapshotRow, PositionRow

if TYPE_CHECKING:
    from scout.trading.calibration import CalibrationTracker

logger = logging.getLogger(__name__)


def _utcnow() -> datetime.datetime:
    """Return current UTC datetime (timezone-aware)."""
    return datetime.datetime.now(datetime.UTC)


class PortfolioManager:
    """Manage open positions, compute P&L, and snapshot portfolio state.

    Args:
        session: SQLAlchemy Session for DB reads/writes.
        calibration_tracker: CalibrationTracker for filling resolved outcomes.
        balance: Current portfolio cash balance in USD.
        starting_balance: Initial portfolio balance used for ROI calculation.
    """

    def __init__(
        self,
        session: Session,
        calibration_tracker: CalibrationTracker,
        balance: float = 200.0,
        starting_balance: float = 200.0,
    ) -> None:
        self.session = session
        self.calibration_tracker = calibration_tracker
        self.balance = balance
        self.starting_balance = starting_balance

    async def mark_to_market(
        self, price_fetcher: Callable[[str], Awaitable[float]]
    ) -> int:
        """Refresh all open positions with current prices and recalculate unrealized P&L.

        Args:
            price_fetcher: Async callable accepting condition_id, returning current price.

        Returns:
            Number of positions updated.
        """
        open_positions = (
            self.session.query(PositionRow).filter_by(status="open").all()
        )
        updated = 0
        for pos in open_positions:
            try:
                current_price = await price_fetcher(pos.condition_id)
                pos.current_price = current_price
                if pos.side == "YES":
                    pos.unrealized_pnl = (current_price - pos.entry_price) * pos.shares
                else:  # NO
                    pos.unrealized_pnl = (pos.entry_price - current_price) * pos.shares
                updated += 1
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Failed to fetch price for %s: %s", pos.condition_id, exc
                )
        self.session.commit()
        logger.info("mark_to_market: updated %d open positions", updated)
        return updated

    def settle_market(
        self, condition_id: str, winning_outcome: str
    ) -> tuple[float, int]:
        """Close all open positions for a resolved market.

        Args:
            condition_id: The resolved market's condition ID.
            winning_outcome: "YES" or "NO" — the winning side.

        Returns:
            Tuple of (total_realized_pnl, positions_closed_count).
        """
        open_positions = (
            self.session.query(PositionRow)
            .filter_by(condition_id=condition_id, status="open")
            .all()
        )
        total_realized_pnl = 0.0
        closed_at = _utcnow()

        for pos in open_positions:
            if pos.side == winning_outcome:
                payout = pos.shares * 1.0
            else:
                payout = 0.0

            realized_pnl = payout - pos.size_usd
            pos.status = "closed"
            pos.closed_at = closed_at
            pos.unrealized_pnl = 0.0
            # Store realized P&L by setting unrealized to 0 — the caller uses
            # total_realized_pnl from our return value; snapshots query all closed
            # positions and use a convention: realized P&L = payout - size_usd.
            # We track realized_pnl per-position via the sign of (payout - size_usd).
            # To enable win_rate calculation in take_snapshot, persist realized_pnl
            # as a sentinel in current_price (negative = loss, positive = win) is
            # incorrect. Instead we track via a separate attribute approach:
            # Since PositionRow has no realized_pnl column, we use current_price
            # to store payout for win/loss detection: 1.0*shares = win, 0.0 = loss.
            # Simpler: store (payout - size_usd) sign in current_price after close.
            # Actually: store the final payout in current_price so take_snapshot
            # can derive win (current_price > 0 after close means paid out).
            # Best approach: use current_price=1.0 for win, current_price=0.0 for loss.
            pos.current_price = 1.0 if pos.side == winning_outcome else 0.0

            total_realized_pnl += realized_pnl
            self.balance += payout

            logger.debug(
                "Settled position %d: %s %s -> payout=%.2f realized=%.2f",
                pos.id,
                pos.side,
                condition_id,
                payout,
                realized_pnl,
            )

        self.session.commit()
        count = len(open_positions)
        logger.info(
            "settle_market %s (%s): closed %d positions, total_realized_pnl=%.2f",
            condition_id,
            winning_outcome,
            count,
            total_realized_pnl,
        )
        return total_realized_pnl, count

    async def check_resolutions(
        self, gamma_client
    ) -> list[tuple[str, float]]:
        """Check all open position markets for resolution and settle if resolved.

        For each resolved market:
        1. Calls settle_market to close positions and update balance.
        2. Calls calibration_tracker.fill_outcome to record actual outcome.

        Args:
            gamma_client: GammaClient (or mock) with fetch_market_by_condition method.

        Returns:
            List of (condition_id, realized_pnl) for each settled market.
        """
        open_positions = (
            self.session.query(PositionRow).filter_by(status="open").all()
        )
        unique_condition_ids = list({pos.condition_id for pos in open_positions})

        results: list[tuple[str, float]] = []
        now = _utcnow()

        for condition_id in unique_condition_ids:
            try:
                market = await gamma_client.fetch_market_by_condition(condition_id)
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Failed to fetch market %s: %s", condition_id, exc
                )
                continue

            # Market is resolved when active=False
            if market.active:
                logger.debug("Market %s still active, skipping", condition_id)
                continue

            winning_outcome = market.winning_outcome
            realized_pnl, count = self.settle_market(condition_id, winning_outcome)

            outcome_float = 1.0 if winning_outcome == "YES" else 0.0
            self.calibration_tracker.fill_outcome(condition_id, outcome_float, now)

            results.append((condition_id, realized_pnl))
            logger.info(
                "Resolved market %s: winning=%s realized_pnl=%.2f positions=%d",
                condition_id,
                winning_outcome,
                realized_pnl,
                count,
            )

        return results

    def take_snapshot(self) -> PortfolioSnapshotRow:
        """Create and persist a portfolio snapshot with current state.

        Computes:
        - unrealized_pnl: sum of unrealized P&L from open positions
        - realized_pnl: sum of (payout - size_usd) from closed positions
        - roi: (balance + unrealized_pnl - starting_balance) / starting_balance
        - win_rate: fraction of closed positions where payout > 0

        Returns:
            The persisted PortfolioSnapshotRow.
        """
        open_positions = (
            self.session.query(PositionRow).filter_by(status="open").all()
        )
        closed_positions = (
            self.session.query(PositionRow).filter_by(status="closed").all()
        )

        open_count = len(open_positions)
        unrealized_pnl = sum(p.unrealized_pnl for p in open_positions)

        # Total current value of open positions (invested capital + unrealized P&L)
        position_value = sum(p.size_usd + p.unrealized_pnl for p in open_positions)

        # Realized P&L for closed positions: current_price encodes win (1.0) or loss (0.0)
        # payout = current_price * shares; realized = payout - size_usd
        realized_pnl = sum(
            (p.current_price * p.shares) - p.size_usd for p in closed_positions
        )

        # Win rate: closed positions where payout > 0 (current_price = 1.0 = won)
        wins = sum(1 for p in closed_positions if p.current_price > 0.5)
        total_closed = len(closed_positions)
        win_rate = wins / total_closed if total_closed > 0 else 0.0

        # ROI: total portfolio value (cash + open position values) vs starting balance
        roi = (self.balance + position_value - self.starting_balance) / self.starting_balance

        snapshot = PortfolioSnapshotRow(
            balance=self.balance,
            unrealized_pnl=unrealized_pnl,
            realized_pnl=realized_pnl,
            roi=roi,
            win_rate=win_rate,
            open_positions=open_count,
        )
        self.session.add(snapshot)
        self.session.commit()

        logger.info(
            "Portfolio snapshot: balance=%.2f unrealized=%.2f realized=%.2f "
            "roi=%.4f win_rate=%.2f open=%d",
            self.balance,
            unrealized_pnl,
            realized_pnl,
            roi,
            win_rate,
            open_count,
        )
        return snapshot
