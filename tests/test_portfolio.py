"""Tests for PortfolioManager: mark_to_market, settle_market, check_resolutions, take_snapshot."""

from __future__ import annotations

import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from scout.db.models import (
    Base,
    CalibrationLogRow,
    MarketRow,
    PortfolioSnapshotRow,
    PositionRow,
    TradeRow,
    RecommendationRow,
)
from scout.models import Market
from scout.trading.portfolio import PortfolioManager


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def engine():
    eng = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(eng)
    return eng


@pytest.fixture()
def session(engine):
    with Session(engine) as sess:
        yield sess


def _seed_market(session: Session, condition_id: str = "cond1", active: bool = True) -> MarketRow:
    """Insert a minimal MarketRow."""
    market = MarketRow(
        condition_id=condition_id,
        question="Test market",
        description="desc",
        volume_24h=1000.0,
        liquidity=5000.0,
        end_date=datetime.datetime(2026, 12, 31, tzinfo=datetime.timezone.utc),
        active=active,
    )
    session.add(market)
    session.flush()
    return market


def _seed_recommendation(session: Session, condition_id: str = "cond1") -> RecommendationRow:
    rec = RecommendationRow(
        condition_id=condition_id,
        side="YES",
        ai_probability=65.0,
        market_price=0.55,
        edge=0.10,
        confidence="medium",
        reasoning="test",
    )
    session.add(rec)
    session.flush()
    return rec


def _seed_position(
    session: Session,
    condition_id: str = "cond1",
    side: str = "YES",
    entry_price: float = 0.55,
    current_price: float = 0.55,
    shares: float = 18.0,
    size_usd: float = 10.0,
    unrealized_pnl: float = 0.0,
    status: str = "open",
    closed_at: datetime.datetime | None = None,
    realized_pnl: float = 0.0,  # ignored, kept for API compatibility
) -> PositionRow:
    """Insert a minimal position (with required trade FK)."""
    _seed_market(session, condition_id)
    rec = _seed_recommendation(session, condition_id)
    trade = TradeRow(
        condition_id=condition_id,
        recommendation_id=rec.id,
        side=side,
        entry_price=entry_price,
        size_usd=size_usd,
        shares=shares,
        slippage=0.01,
    )
    session.add(trade)
    session.flush()

    pos = PositionRow(
        condition_id=condition_id,
        trade_id=trade.id,
        side=side,
        entry_price=entry_price,
        current_price=current_price,
        shares=shares,
        size_usd=size_usd,
        unrealized_pnl=unrealized_pnl,
        status=status,
        closed_at=closed_at,
    )
    session.add(pos)
    session.flush()
    return pos


def _make_portfolio(
    session: Session,
    balance: float = 200.0,
    starting_balance: float = 200.0,
    calibration_tracker=None,
) -> PortfolioManager:
    if calibration_tracker is None:
        from scout.trading.calibration import CalibrationTracker
        calibration_tracker = CalibrationTracker(session)
    return PortfolioManager(
        session=session,
        calibration_tracker=calibration_tracker,
        balance=balance,
        starting_balance=starting_balance,
    )


# ---------------------------------------------------------------------------
# mark_to_market tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_mark_to_market_updates_open_positions(session):
    """mark_to_market sets current_price and recalculates unrealized P&L for open positions."""
    _seed_position(session, condition_id="cond1", side="YES", entry_price=0.50, shares=20.0, size_usd=10.0)
    session.commit()

    pm = _make_portfolio(session)

    async def fake_fetcher(condition_id: str) -> float:
        return 0.60  # price goes up

    count = await pm.mark_to_market(fake_fetcher)
    assert count == 1

    pos = session.query(PositionRow).filter_by(condition_id="cond1").one()
    assert abs(pos.current_price - 0.60) < 1e-6
    # YES side: unrealized_pnl = (current - entry) * shares = (0.60 - 0.50) * 20 = 2.0
    assert abs(pos.unrealized_pnl - 2.0) < 1e-6


@pytest.mark.asyncio
async def test_mark_to_market_no_side_yes_pnl_formula(session):
    """YES side: P&L = (current - entry) * shares."""
    _seed_position(session, condition_id="cond2", side="YES", entry_price=0.70, shares=10.0)
    session.commit()
    pm = _make_portfolio(session)

    async def fetcher(cid: str) -> float:
        return 0.80

    await pm.mark_to_market(fetcher)
    pos = session.query(PositionRow).filter_by(condition_id="cond2").one()
    assert abs(pos.unrealized_pnl - 1.0) < 1e-6  # (0.80 - 0.70) * 10


@pytest.mark.asyncio
async def test_mark_to_market_no_side_pnl_formula(session):
    """NO side: P&L = (entry - current) * shares (profits if price falls)."""
    _seed_position(session, condition_id="cond3", side="NO", entry_price=0.40, shares=15.0)
    session.commit()
    pm = _make_portfolio(session)

    async def fetcher(cid: str) -> float:
        return 0.30  # price falls = profit for NO

    await pm.mark_to_market(fetcher)
    pos = session.query(PositionRow).filter_by(condition_id="cond3").one()
    # (entry - current) * shares = (0.40 - 0.30) * 15 = 1.5
    assert abs(pos.unrealized_pnl - 1.5) < 1e-6


@pytest.mark.asyncio
async def test_mark_to_market_skips_closed_positions(session):
    """mark_to_market only updates open positions."""
    _seed_position(
        session, condition_id="cond4", side="YES", entry_price=0.50, current_price=0.50,
        unrealized_pnl=0.0, status="closed",
        closed_at=datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc),
    )
    session.commit()
    pm = _make_portfolio(session)

    async def fetcher(cid: str) -> float:
        return 0.99

    count = await pm.mark_to_market(fetcher)
    assert count == 0

    pos = session.query(PositionRow).filter_by(condition_id="cond4").one()
    assert abs(pos.current_price - 0.50) < 1e-6  # unchanged


@pytest.mark.asyncio
async def test_mark_to_market_multiple_positions(session):
    """mark_to_market updates all open positions and returns count."""
    _seed_position(session, condition_id="cond5", side="YES", entry_price=0.50, shares=10.0)
    _seed_position(session, condition_id="cond6", side="YES", entry_price=0.60, shares=10.0)
    session.commit()
    pm = _make_portfolio(session)

    async def fetcher(cid: str) -> float:
        return 0.70

    count = await pm.mark_to_market(fetcher)
    assert count == 2


# ---------------------------------------------------------------------------
# settle_market tests
# ---------------------------------------------------------------------------

def test_settle_market_winning_position(session):
    """Winning position: payout = shares * 1.0, realized_pnl = payout - size_usd."""
    pos = _seed_position(
        session, condition_id="cond10", side="YES", entry_price=0.55,
        shares=18.18, size_usd=10.0
    )
    session.commit()
    pm = _make_portfolio(session, balance=190.0)

    total_pnl, count = pm.settle_market("cond10", "YES")

    assert count == 1
    expected_payout = 18.18 * 1.0
    expected_realized = expected_payout - 10.0
    assert abs(total_pnl - expected_realized) < 1e-4

    pos_db = session.get(PositionRow, pos.id)
    assert pos_db.status == "closed"
    assert pos_db.closed_at is not None
    assert abs(pos_db.unrealized_pnl) < 1e-6

    # Balance incremented by payout
    assert abs(pm.balance - (190.0 + expected_payout)) < 1e-4


def test_settle_market_losing_position(session):
    """Losing position: payout = 0, realized_pnl = -size_usd."""
    pos = _seed_position(
        session, condition_id="cond11", side="YES", entry_price=0.55,
        shares=18.18, size_usd=10.0
    )
    session.commit()
    pm = _make_portfolio(session, balance=190.0)

    total_pnl, count = pm.settle_market("cond11", "NO")  # YES position loses

    assert count == 1
    assert abs(total_pnl - (-10.0)) < 1e-6
    assert abs(pm.balance - 190.0) < 1e-6  # no payout


def test_settle_market_no_side_wins(session):
    """NO side wins when winning_outcome='NO'."""
    pos = _seed_position(
        session, condition_id="cond12", side="NO", entry_price=0.40,
        shares=25.0, size_usd=10.0
    )
    session.commit()
    pm = _make_portfolio(session, balance=190.0)

    total_pnl, count = pm.settle_market("cond12", "NO")

    expected_payout = 25.0 * 1.0
    expected_realized = expected_payout - 10.0
    assert abs(total_pnl - expected_realized) < 1e-4
    assert abs(pm.balance - (190.0 + expected_payout)) < 1e-4


def test_settle_market_mixed_positions(session):
    """Multiple positions in same market: correct per-position P&L."""
    # Seed market first, then add two positions manually
    _seed_market(session, "cond13")
    rec1 = _seed_recommendation(session, "cond13")
    trade1 = TradeRow(
        condition_id="cond13", recommendation_id=rec1.id, side="YES",
        entry_price=0.60, size_usd=6.0, shares=10.0, slippage=0.01,
    )
    session.add(trade1)
    session.flush()
    pos1 = PositionRow(
        condition_id="cond13", trade_id=trade1.id, side="YES",
        entry_price=0.60, current_price=0.60, shares=10.0, size_usd=6.0,
        unrealized_pnl=0.0, status="open",
    )
    session.add(pos1)

    rec2 = _seed_recommendation(session, "cond13")
    trade2 = TradeRow(
        condition_id="cond13", recommendation_id=rec2.id, side="NO",
        entry_price=0.40, size_usd=5.0, shares=12.0, slippage=0.01,
    )
    session.add(trade2)
    session.flush()
    pos2 = PositionRow(
        condition_id="cond13", trade_id=trade2.id, side="NO",
        entry_price=0.40, current_price=0.40, shares=12.0, size_usd=5.0,
        unrealized_pnl=0.0, status="open",
    )
    session.add(pos2)
    session.commit()

    pm = _make_portfolio(session, balance=189.0)
    total_pnl, count = pm.settle_market("cond13", "YES")

    assert count == 2
    # YES wins: payout=10, realized=10-6=4
    # NO loses: payout=0, realized=0-5=-5
    assert abs(total_pnl - (4.0 - 5.0)) < 1e-4


def test_settle_market_no_open_positions(session):
    """settle_market returns (0.0, 0) when no open positions for condition."""
    _seed_market(session, "cond_empty")
    session.commit()
    pm = _make_portfolio(session)
    total_pnl, count = pm.settle_market("cond_empty", "YES")
    assert total_pnl == 0.0
    assert count == 0


# ---------------------------------------------------------------------------
# take_snapshot tests
# ---------------------------------------------------------------------------

def test_take_snapshot_empty_portfolio(session):
    """Snapshot with no positions: zeros, ROI based only on balance."""
    session.commit()
    pm = _make_portfolio(session, balance=200.0, starting_balance=200.0)

    snap = pm.take_snapshot()

    assert isinstance(snap, PortfolioSnapshotRow)
    assert abs(snap.balance - 200.0) < 1e-6
    assert abs(snap.unrealized_pnl) < 1e-6
    assert abs(snap.realized_pnl) < 1e-6
    assert abs(snap.roi) < 1e-6
    assert abs(snap.win_rate) < 1e-6
    assert snap.open_positions == 0
    assert snap.snapshot_at is not None


def test_take_snapshot_with_open_position(session):
    """Snapshot sums unrealized P&L from open positions."""
    _seed_position(
        session, condition_id="cond20", side="YES", unrealized_pnl=5.0, status="open"
    )
    session.commit()
    pm = _make_portfolio(session, balance=190.0, starting_balance=200.0)

    snap = pm.take_snapshot()

    assert snap.open_positions == 1
    assert abs(snap.unrealized_pnl - 5.0) < 1e-6


def test_take_snapshot_roi_calculation(session):
    """ROI = (balance + position_value - starting) / starting."""
    _seed_position(
        session, condition_id="cond21", side="YES", unrealized_pnl=10.0,
        size_usd=10.0, status="open",
    )
    session.commit()
    # Balance 190 (spent 10), position value = size(10) + unrealized(10) = 20, starting 200
    pm = _make_portfolio(session, balance=190.0, starting_balance=200.0)

    snap = pm.take_snapshot()

    # Total value = 190 + 20 = 210; ROI = (210 - 200) / 200 = 0.05
    expected_roi = (190.0 + (10.0 + 10.0) - 200.0) / 200.0  # = 0.05
    assert abs(snap.roi - expected_roi) < 1e-6


def test_take_snapshot_win_rate(session):
    """win_rate = wins / total_closed."""
    # Winning closed position: current_price=1.0 (convention: win)
    _seed_position(
        session, condition_id="cond22",
        side="YES", status="closed",
        current_price=1.0,  # win encoding
        unrealized_pnl=0.0, size_usd=10.0, shares=20.0,
        closed_at=datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc),
    )
    session.commit()
    # Losing closed position: current_price=0.0 (convention: loss)
    _seed_position(
        session, condition_id="cond23",
        side="YES", status="closed",
        current_price=0.0,  # loss encoding
        unrealized_pnl=0.0, size_usd=10.0, shares=20.0,
        closed_at=datetime.datetime(2026, 1, 2, tzinfo=datetime.timezone.utc),
    )
    session.commit()

    pm = _make_portfolio(session, balance=195.0, starting_balance=200.0)
    snap = pm.take_snapshot()

    # 1 win, 1 loss -> win_rate = 0.5
    assert abs(snap.win_rate - 0.5) < 1e-6


def test_take_snapshot_persisted(session):
    """Snapshot is persisted to DB."""
    session.commit()
    pm = _make_portfolio(session, balance=200.0)
    snap = pm.take_snapshot()
    session.commit()

    loaded = session.get(PortfolioSnapshotRow, snap.id)
    assert loaded is not None
    assert abs(loaded.balance - 200.0) < 1e-6


# ---------------------------------------------------------------------------
# check_resolutions tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_check_resolutions_settles_resolved_market(session):
    """check_resolutions calls settle_market for resolved (inactive) markets."""
    pos = _seed_position(
        session, condition_id="cond30", side="YES", entry_price=0.55,
        shares=18.0, size_usd=10.0
    )
    session.commit()

    cal = CalibrationLogRow(
        condition_id="cond30",
        ai_probability=70.0,
        market_price_at_prediction=0.55,
    )
    session.add(cal)
    session.commit()

    mock_tracker = MagicMock()

    pm = _make_portfolio(session, balance=190.0, calibration_tracker=mock_tracker)

    # Simulate resolved market: active=False
    mock_market = Market(
        condition_id="cond30",
        question="Test?",
        description="Test market",
        end_date="2026-01-01T00:00:00Z",
        active=False,
        winning_outcome="YES",
    )

    mock_gamma = AsyncMock()
    mock_gamma.fetch_market_by_condition.return_value = mock_market

    results = await pm.check_resolutions(mock_gamma)

    assert len(results) == 1
    assert results[0][0] == "cond30"  # condition_id

    # Position should be closed
    pos_db = session.get(PositionRow, pos.id)
    assert pos_db.status == "closed"


@pytest.mark.asyncio
async def test_check_resolutions_calls_fill_outcome(session):
    """check_resolutions calls calibration_tracker.fill_outcome for each resolved market."""
    _seed_position(session, condition_id="cond31", side="YES")
    session.commit()

    mock_tracker = MagicMock()
    mock_tracker.fill_outcome = MagicMock(return_value=1)

    pm = _make_portfolio(session, calibration_tracker=mock_tracker)

    mock_market = Market(
        condition_id="cond31",
        question="Test?",
        description="Test market",
        end_date="2026-01-01T00:00:00Z",
        active=False,
        winning_outcome="YES",
    )

    mock_gamma = AsyncMock()
    mock_gamma.fetch_market_by_condition.return_value = mock_market

    await pm.check_resolutions(mock_gamma)

    # fill_outcome must be called with (condition_id, 1.0, <datetime>)
    mock_tracker.fill_outcome.assert_called_once()
    call_args = mock_tracker.fill_outcome.call_args[0]
    assert call_args[0] == "cond31"
    assert abs(call_args[1] - 1.0) < 1e-6  # YES = 1.0
    assert isinstance(call_args[2], datetime.datetime)


@pytest.mark.asyncio
async def test_check_resolutions_no_outcome_for_active_market(session):
    """check_resolutions does NOT settle active markets."""
    _seed_position(session, condition_id="cond32", side="YES")
    session.commit()

    mock_tracker = MagicMock()
    pm = _make_portfolio(session, calibration_tracker=mock_tracker)

    mock_market = Market(
        condition_id="cond32",
        question="Test?",
        description="Test market",
        end_date="2027-12-31T00:00:00Z",
        active=True,
        winning_outcome=None,
    )

    mock_gamma = AsyncMock()
    mock_gamma.fetch_market_by_condition.return_value = mock_market

    results = await pm.check_resolutions(mock_gamma)

    assert results == []
    mock_tracker.fill_outcome.assert_not_called()


@pytest.mark.asyncio
async def test_check_resolutions_fill_outcome_no_for_no_win(session):
    """fill_outcome called with 0.0 when winning_outcome='NO'."""
    _seed_position(session, condition_id="cond33", side="NO")
    session.commit()

    mock_tracker = MagicMock()
    mock_tracker.fill_outcome = MagicMock(return_value=1)
    pm = _make_portfolio(session, calibration_tracker=mock_tracker)

    mock_market = Market(
        condition_id="cond33",
        question="Test?",
        description="Test market",
        end_date="2026-01-01T00:00:00Z",
        active=False,
        winning_outcome="NO",
    )

    mock_gamma = AsyncMock()
    mock_gamma.fetch_market_by_condition.return_value = mock_market

    await pm.check_resolutions(mock_gamma)

    call_args = mock_tracker.fill_outcome.call_args[0]
    assert abs(call_args[1] - 0.0) < 1e-6  # NO = 0.0
