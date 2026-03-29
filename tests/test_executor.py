"""Integration tests for PaperTradeExecutor (RED phase)."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from scout.db.models import (
    Base,
    CalibrationLogRow,
    MarketRow,
    PositionRow,
    RecommendationRow,
    TradeRow,
)
from scout.trading.executor import InsufficientBalanceError, PaperTradeExecutor


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def engine():
    """In-memory SQLite engine with all tables."""
    eng = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(eng)
    return eng


@pytest.fixture()
def session(engine):
    """Session scoped to each test."""
    with Session(engine) as sess:
        yield sess


@pytest.fixture()
def market(session) -> MarketRow:
    """Insert a test MarketRow with known condition_id."""
    import datetime

    now = datetime.datetime(2026, 3, 29, 12, 0, 0)
    row = MarketRow(
        condition_id="0xtest_market",
        question="Will X happen?",
        description="Test market",
        volume_24h=100_000.0,
        liquidity=50_000.0,
        end_date=now,
        active=True,
        last_scanned_at=now,
        created_at=now,
        updated_at=now,
    )
    session.add(row)
    session.commit()
    return row


@pytest.fixture()
def recommendation_row(session, market) -> RecommendationRow:
    """Insert a test RecommendationRow."""
    row = RecommendationRow(
        condition_id="0xtest_market",
        side="YES",
        ai_probability=65.0,
        market_price=0.50,
        edge=0.15,
        confidence="HIGH",
        reasoning="Strong edge detected",
        composite_score=0.75,
        status="active",
    )
    session.add(row)
    session.commit()
    return row


def make_recommendation(
    condition_id: str = "0xtest_market",
    side: str = "YES",
    ai_probability: int = 65,
    market_price: float = 0.50,
    position_size_usd: float = 20.0,
    liquidity: float = 10_000.0,
) -> dict:
    """Create a recommendation dict matching pipeline output format."""
    return {
        "condition_id": condition_id,
        "side": side,
        "ai_probability": ai_probability,
        "market_price": market_price,
        "edge": 0.15,
        "confidence": "HIGH",
        "reasoning": "Test reason",
        "composite_score": 0.75,
        "position_size_usd": position_size_usd,
        "liquidity": liquidity,
    }


# ---------------------------------------------------------------------------
# Tests: PaperTradeExecutor.execute_trade
# ---------------------------------------------------------------------------

class TestExecuteTradeCreatesRows:
    def test_creates_trade_row(self, session, market, recommendation_row):
        """execute_trade must persist a TradeRow."""
        executor = PaperTradeExecutor(session=session)
        rec = make_recommendation()
        trade = executor.execute_trade(rec, recommendation_id=recommendation_row.id)

        assert trade.id is not None
        assert trade.condition_id == "0xtest_market"
        assert trade.side == "YES"
        assert trade.size_usd == 20.0

    def test_creates_position_row(self, session, market, recommendation_row):
        """execute_trade must create a linked PositionRow."""
        executor = PaperTradeExecutor(session=session)
        rec = make_recommendation()
        trade = executor.execute_trade(rec, recommendation_id=recommendation_row.id)

        positions = session.query(PositionRow).filter_by(trade_id=trade.id).all()
        assert len(positions) == 1
        pos = positions[0]
        assert pos.status == "open"
        assert pos.unrealized_pnl == 0.0
        assert pos.current_price == trade.entry_price

    def test_creates_calibration_log_row(self, session, market, recommendation_row):
        """execute_trade must create a CalibrationLogRow with NULL actual_outcome."""
        executor = PaperTradeExecutor(session=session)
        rec = make_recommendation()
        executor.execute_trade(rec, recommendation_id=recommendation_row.id)

        cal_rows = session.query(CalibrationLogRow).filter_by(
            condition_id="0xtest_market"
        ).all()
        assert len(cal_rows) == 1
        cal = cal_rows[0]
        assert cal.actual_outcome is None
        assert cal.resolved_at is None
        assert cal.ai_probability == 65.0
        assert cal.market_price_at_prediction == 0.50


class TestSlippageInTrade:
    def test_entry_price_includes_slippage(self, session, market, recommendation_row):
        """Entry price must exceed raw market_price due to slippage."""
        executor = PaperTradeExecutor(session=session)
        rec = make_recommendation(market_price=0.50)
        trade = executor.execute_trade(rec, recommendation_id=recommendation_row.id)

        assert trade.entry_price > 0.50
        assert trade.slippage > 0.0

    def test_shares_computed_from_entry_price(self, session, market, recommendation_row):
        """Shares = size_usd / entry_price."""
        executor = PaperTradeExecutor(session=session)
        rec = make_recommendation(position_size_usd=20.0)
        trade = executor.execute_trade(rec, recommendation_id=recommendation_row.id)

        expected_shares = 20.0 / trade.entry_price
        assert trade.shares == pytest.approx(expected_shares)

    def test_trade_row_slippage_value_stored(self, session, market, recommendation_row):
        """TradeRow.slippage column stores the slippage used."""
        executor = PaperTradeExecutor(session=session)
        rec = make_recommendation()
        trade = executor.execute_trade(rec, recommendation_id=recommendation_row.id)

        assert 0.01 <= trade.slippage <= 0.03


class TestBalanceManagement:
    def test_balance_decrements_after_trade(self, session, market, recommendation_row):
        """Balance decreases by size_usd after successful trade."""
        executor = PaperTradeExecutor(session=session, starting_balance=200.0)
        rec = make_recommendation(position_size_usd=20.0)
        executor.execute_trade(rec, recommendation_id=recommendation_row.id)

        assert executor.get_balance() == pytest.approx(180.0)

    def test_default_starting_balance_is_200(self, session):
        """Default starting balance must be 200.0."""
        executor = PaperTradeExecutor(session=session)
        assert executor.get_balance() == 200.0

    def test_sequential_trades_accumulate_balance_decrement(
        self, session, market, recommendation_row
    ):
        """Multiple trades each decrement balance correctly."""
        executor = PaperTradeExecutor(session=session, starting_balance=200.0)

        # Insert second recommendation row for second trade
        import datetime

        rec2 = RecommendationRow(
            condition_id="0xtest_market",
            side="NO",
            ai_probability=35.0,
            market_price=0.50,
            edge=0.15,
            confidence="HIGH",
            reasoning="Second trade",
            composite_score=0.70,
            status="active",
        )
        session.add(rec2)
        session.commit()

        rec = make_recommendation(position_size_usd=20.0)
        executor.execute_trade(rec, recommendation_id=recommendation_row.id)
        executor.execute_trade(rec, recommendation_id=rec2.id)

        assert executor.get_balance() == pytest.approx(160.0)


class TestInsufficientBalance:
    def test_raises_when_size_exceeds_balance(self, session, market, recommendation_row):
        """execute_trade raises InsufficientBalanceError when overdrawing."""
        executor = PaperTradeExecutor(session=session, starting_balance=10.0)
        rec = make_recommendation(position_size_usd=50.0)

        with pytest.raises(InsufficientBalanceError):
            executor.execute_trade(rec, recommendation_id=recommendation_row.id)

    def test_balance_unchanged_on_failed_trade(self, session, market, recommendation_row):
        """Balance stays intact when trade fails due to insufficient funds."""
        executor = PaperTradeExecutor(session=session, starting_balance=10.0)
        rec = make_recommendation(position_size_usd=50.0)

        try:
            executor.execute_trade(rec, recommendation_id=recommendation_row.id)
        except InsufficientBalanceError:
            pass

        assert executor.get_balance() == 10.0

    def test_no_rows_created_on_failed_trade(self, session, market, recommendation_row):
        """No TradeRow/PositionRow/CalibrationLogRow created when balance check fails."""
        executor = PaperTradeExecutor(session=session, starting_balance=10.0)
        rec = make_recommendation(position_size_usd=50.0)

        try:
            executor.execute_trade(rec, recommendation_id=recommendation_row.id)
        except InsufficientBalanceError:
            pass

        assert session.query(TradeRow).count() == 0
        assert session.query(PositionRow).count() == 0
        assert session.query(CalibrationLogRow).count() == 0


class TestExecuteTrades:
    def test_execute_trades_returns_list_of_trade_rows(
        self, session, market, recommendation_row
    ):
        """execute_trades processes a list and returns TradeRow list."""
        executor = PaperTradeExecutor(session=session, starting_balance=200.0)
        rec = make_recommendation(position_size_usd=10.0)
        results = executor.execute_trades([(rec, recommendation_row.id)])

        assert len(results) == 1
        assert isinstance(results[0], TradeRow)

    def test_execute_trades_skips_insufficient_balance(
        self, session, market, recommendation_row
    ):
        """execute_trades skips trades that would overdraw balance."""
        executor = PaperTradeExecutor(session=session, starting_balance=15.0)
        rec1 = make_recommendation(position_size_usd=10.0)  # succeeds
        rec2 = make_recommendation(position_size_usd=10.0)  # fails (only 5 left)

        results = executor.execute_trades([
            (rec1, recommendation_row.id),
            (rec2, recommendation_row.id),
        ])

        assert len(results) == 1
        assert executor.get_balance() == pytest.approx(5.0)

    def test_execute_trades_empty_list_returns_empty(self, session):
        """Empty input yields empty output."""
        executor = PaperTradeExecutor(session=session)
        results = executor.execute_trades([])
        assert results == []


class TestLiquidityDefault:
    def test_default_liquidity_used_when_not_in_rec(
        self, session, market, recommendation_row
    ):
        """When liquidity is absent from recommendation dict, default 10_000 is used."""
        executor = PaperTradeExecutor(session=session)
        rec = make_recommendation()
        del rec["liquidity"]  # remove liquidity key
        trade = executor.execute_trade(rec, recommendation_id=recommendation_row.id)

        # Slippage should still be in valid range (not crash)
        assert 0.01 <= trade.slippage <= 0.03
