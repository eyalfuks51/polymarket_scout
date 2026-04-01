"""Paper trade executor with balance management and calibration logging.

Turns analysis recommendations into tracked positions with realistic
slippage simulation. Manages portfolio balance starting at $200.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from sqlalchemy.orm import Session

from scout.db.models import CalibrationLogRow, PositionRow, TradeRow
from scout.trading.slippage import apply_slippage, estimate_slippage

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)

_DEFAULT_STARTING_BALANCE = 200.0
_DEFAULT_LIQUIDITY = 10_000.0


class InsufficientBalanceError(Exception):
    """Raised when trade size exceeds available portfolio balance."""


# Alias matching the plan's named identifier
InsufficientBalance = InsufficientBalanceError


class PaperTradeExecutor:
    """Execute paper trades from analysis recommendations.

    Manages portfolio balance, applies slippage to entry prices, creates
    trade/position/calibration records, and tracks running balance.

    Args:
        session: SQLAlchemy Session for DB writes.
        starting_balance: Initial portfolio balance in USD (default $200).
    """

    def __init__(
        self, session: Session, starting_balance: float = _DEFAULT_STARTING_BALANCE
    ) -> None:
        self.session = session
        self.balance = starting_balance

    def execute_trade(self, recommendation: dict, recommendation_id: int) -> TradeRow | None:
        """Execute a single paper trade from a recommendation dict.

        Steps:
        0a. Skip if condition_id already has an open position (duplicate guard)
        0b. Skip if position_size_usd <= 0 (zero/below-minimum guard)
        1. Validate balance >= position_size_usd
        2. Estimate slippage from trade size and market liquidity
        3. Apply slippage to get entry price
        4. Calculate shares = size_usd / entry_price
        5. Persist TradeRow, PositionRow, CalibrationLogRow
        6. Decrement balance
        7. Commit and return TradeRow

        Args:
            recommendation: Pipeline recommendation dict with keys:
                condition_id, side, ai_probability, market_price,
                position_size_usd, and optionally liquidity.
            recommendation_id: FK to the RecommendationRow.id.

        Returns:
            The persisted TradeRow, or None if the trade was skipped.

        Raises:
            InsufficientBalanceError: If position_size_usd exceeds current balance.
        """
        size_usd: float = recommendation["position_size_usd"]
        condition_id: str = recommendation["condition_id"]
        side: str = recommendation["side"]
        ai_probability: float = float(recommendation["ai_probability"])
        market_price: float = recommendation["market_price"]
        liquidity: float = recommendation.get("liquidity", _DEFAULT_LIQUIDITY)

        logger.info(
            "Guard check: condition_id=%s, side=%s, size=%.2f",
            condition_id,
            side,
            size_usd,
        )

        # Step 0a: SKIP side guard — never trade a SKIP recommendation
        if side.upper() == "SKIP":
            logger.info("Skipping %s: side is SKIP — not a tradeable signal", condition_id)
            return None

        # Step 0b: Duplicate position guard
        existing = (
            self.session.query(PositionRow)
            .filter_by(condition_id=condition_id, status="open")
            .first()
        )
        if existing is not None:
            logger.info(
                "Skipping %s: already has open position (id=%d, side=%s, size=$%.2f)",
                condition_id,
                existing.id,
                existing.side,
                existing.size_usd,
            )
            return None

        # Step 0c: Zero or below-minimum trade size guard
        _MIN_TRADE_SIZE = 5.0
        if size_usd <= 0 or size_usd < _MIN_TRADE_SIZE:
            logger.info(
                "Skipping %s: zero or below-minimum trade size ($%.2f)",
                condition_id,
                size_usd,
            )
            return None

        # Step 1: Balance check
        if size_usd > self.balance:
            raise InsufficientBalanceError(
                f"Trade size ${size_usd:.2f} exceeds balance ${self.balance:.2f}"
            )

        # Step 2: Slippage estimation
        slippage = estimate_slippage(size_usd=size_usd, liquidity=liquidity)

        # Step 3: Entry price after slippage
        entry_price = apply_slippage(market_price=market_price, side=side, slippage=slippage)

        # Step 4: Shares calculation
        shares = size_usd / entry_price

        # Step 5a: Persist TradeRow
        trade = TradeRow(
            condition_id=condition_id,
            recommendation_id=recommendation_id,
            side=side,
            entry_price=entry_price,
            size_usd=size_usd,
            shares=shares,
            slippage=slippage,
        )
        self.session.add(trade)
        self.session.flush()  # populate trade.id before PositionRow FK

        # Step 5b: Persist PositionRow
        position = PositionRow(
            condition_id=condition_id,
            trade_id=trade.id,
            side=side,
            entry_price=entry_price,
            current_price=entry_price,
            shares=shares,
            size_usd=size_usd,
            unrealized_pnl=0.0,
            status="open",
        )
        self.session.add(position)

        # Step 5c: Persist CalibrationLogRow
        cal_log = CalibrationLogRow(
            condition_id=condition_id,
            ai_probability=ai_probability,
            market_price_at_prediction=market_price,
            actual_outcome=None,
            resolved_at=None,
        )
        self.session.add(cal_log)

        # Step 6: Decrement balance
        self.balance -= size_usd

        # Step 7: Commit
        self.session.commit()

        logger.info(
            "Paper trade executed: %s %s @ %.4f (slippage=%.4f), balance=%.2f",
            side,
            condition_id,
            entry_price,
            slippage,
            self.balance,
        )
        return trade

    def execute_trades(
        self,
        recommendations: list[tuple[dict, int]],
    ) -> list[TradeRow]:
        """Execute multiple paper trades, skipping any that fail balance check.

        Args:
            recommendations: List of (recommendation_dict, recommendation_id) pairs.

        Returns:
            List of successfully created TradeRow objects.
        """
        results: list[TradeRow] = []
        for rec, rec_id in recommendations:
            try:
                trade = self.execute_trade(rec, recommendation_id=rec_id)
                if trade is not None:
                    results.append(trade)
            except InsufficientBalanceError as exc:
                logger.warning("Skipping trade due to insufficient balance: %s", exc)
        return results

    def get_balance(self) -> float:
        """Return current portfolio balance in USD."""
        return self.balance
