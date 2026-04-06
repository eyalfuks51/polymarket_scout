"""Unit tests for scout/paper_trader.py — paper trading logger.

Uses in-memory SQLite (same pattern as test_executor.py).
All 6 behaviors from the plan are covered.
"""

from __future__ import annotations

import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from scout.db.models import Base, PaperTradeLogRow
from scout.debate import AgentUsage, BearCase, BullCase, DebateResult  # noqa: F401
from scout.fair_value import FairValueResult
from scout.filters import FilterResult
from scout.market_data import MarketData
from scout.models import Market
from scout.pipeline import AnalysisReport
from scout.paper_trader import (
    BANKROLL,
    MAX_OPEN_POSITIONS,
    MAX_POSITION_PCT,
    get_pending_trades,
    get_results_summary,
    log_buy_signal,
    resolve_trades,
)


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


def _make_market(condition_id: str = "0xabc", market_price: float = 0.60) -> MarketData:
    return MarketData(
        condition_id=condition_id,
        question="Will X happen?",
        description="Test description.",
        category="politics",
        market_price=market_price,
        volume_24h=50_000.0,
        liquidity=100_000.0,
        end_date=datetime.datetime(2026, 6, 1, tzinfo=datetime.timezone.utc),
        resolution_criteria="Resolves YES if X happens.",
        tokens=[{"token_id": "t1", "outcome": "YES", "price": market_price}],
    )


def _make_fv_result(fair_value: float = 0.75, edge: float = 0.15) -> FairValueResult:
    return FairValueResult(
        fair_value=fair_value,
        base_rate=0.70,
        llm_adjustment=0.05,
        edge=edge,
        edge_sufficient=True,
        confidence_note="Strong base rate with positive adjustment.",
    )


def _make_debate_result(
    recommendation: str = "BUY_YES",
    calibrated_prob: float = 0.74,
    confidence: str = "HIGH",
    edge: float = 0.14,
    sizing_tier: str = "normal",
) -> DebateResult:
    zero_usage = AgentUsage(input_tokens=0, output_tokens=0, cost_usd=0.0)
    bear = BearCase(
        risk_factors=["risk1"],
        failure_argument="Market will fail.",
        estimated_failure_prob=0.35,
        bear_summary="Risks exist.",
    )
    bull = BullCase(
        success_factors=["cat1"],
        success_argument="Market will succeed.",
        estimated_success_prob=0.75,
        bull_summary="Strong outlook.",
    )
    return DebateResult(
        bear=bear,
        bull=bull,
        calibrated_prob=calibrated_prob,
        calibrator_adjustment=0.04,
        confidence=confidence,
        recommendation=recommendation,
        sizing_tier=sizing_tier,
        edge=edge,
        disagreement_score=0.10,
        extraordinary_flag=False,
        extraordinary_reasoning="",
        raw_adjustment=0.04,
        bear_summary="Risks exist.",
        bull_summary="Strong outlook.",
        bear_usage=zero_usage,
        bull_usage=zero_usage,
        calibrator_usage=zero_usage,
        total_cost_usd=0.05,
    )


def _make_report(
    condition_id: str = "0xabc",
    market_price: float = 0.60,
    recommendation: str = "BUY_YES",
    fv_edge: float = 0.15,
) -> AnalysisReport:
    market = _make_market(condition_id=condition_id, market_price=market_price)
    fv = _make_fv_result(fair_value=0.75, edge=fv_edge)
    debate = _make_debate_result(recommendation=recommendation)
    return AnalysisReport(
        market_data=market,
        filter_result=FilterResult(passed=True, rejection_reasons=[], ambiguity_warning=None),
        context=None,
        fv_result=fv,
        debate_result=debate,
        total_cost_usd=0.05,
    )


# ---------------------------------------------------------------------------
# Test 1: log_buy_signal populates all fields from AnalysisReport
# ---------------------------------------------------------------------------


def test_log_buy_signal_populates_all_fields(session):
    """log_buy_signal creates a PaperTradeLogRow with all fields from report."""
    report = _make_report()
    row = log_buy_signal(session, report)
    session.flush()

    assert row.condition_id == "0xabc"
    assert row.market_question == "Will X happen?"
    assert row.market_price_at_signal == pytest.approx(0.60)
    assert row.fair_value_phase1 == pytest.approx(0.75)
    assert row.calibrated_prob_phase2 == pytest.approx(0.74)
    assert row.confidence == "HIGH"
    assert row.recommendation == "BUY_YES"
    assert row.edge == pytest.approx(0.15)
    assert row.resolution_date == datetime.datetime(2026, 6, 1, tzinfo=datetime.timezone.utc)
    assert row.actual_outcome is None
    assert row.pnl is None
    assert row.logged_at is not None
    assert row.resolved_at is None


# ---------------------------------------------------------------------------
# Test 2: quarter-Kelly stake computation
# ---------------------------------------------------------------------------


def test_log_buy_signal_quarter_kelly_stake_normal(session):
    """quarter_kelly_stake = bankroll * 0.25 * abs(edge), capped at 5% bankroll."""
    # edge = 0.15 → stake = 1000 * 0.25 * 0.15 = 37.5 (under 5% cap of 50)
    report = _make_report(fv_edge=0.15)
    row = log_buy_signal(session, report)
    session.flush()

    expected_stake = BANKROLL * 0.25 * 0.15
    assert row.quarter_kelly_stake == pytest.approx(expected_stake)
    assert row.quarter_kelly_stake < BANKROLL * MAX_POSITION_PCT


def test_log_buy_signal_quarter_kelly_stake_capped(session):
    """When edge is large, stake is capped at MAX_POSITION_PCT * bankroll."""
    # edge = 0.50 → raw = 1000 * 0.25 * 0.5 = 125, capped at 50
    report = _make_report(fv_edge=0.50)
    row = log_buy_signal(session, report)
    session.flush()

    cap = BANKROLL * MAX_POSITION_PCT
    assert row.quarter_kelly_stake == pytest.approx(cap)


# ---------------------------------------------------------------------------
# Test 3: side mapping from recommendation
# ---------------------------------------------------------------------------


def test_log_buy_signal_side_yes_for_buy_yes(session):
    """BUY_YES recommendation sets side='YES'."""
    report = _make_report(recommendation="BUY_YES")
    row = log_buy_signal(session, report)
    session.flush()
    assert row.side == "YES"


def test_log_buy_signal_side_no_for_buy_no(session):
    """BUY_NO recommendation sets side='NO'."""
    report = _make_report(recommendation="BUY_NO")
    row = log_buy_signal(session, report)
    session.flush()
    assert row.side == "NO"


# ---------------------------------------------------------------------------
# Test 4: get_pending_trades returns only unresolved rows, newest first
# ---------------------------------------------------------------------------


def test_get_pending_trades_returns_unresolved_only(session):
    """get_pending_trades returns rows where actual_outcome is None."""
    report1 = _make_report(condition_id="0x001")
    report2 = _make_report(condition_id="0x002")
    report3 = _make_report(condition_id="0x003")

    log_buy_signal(session, report1)
    log_buy_signal(session, report2)
    row3 = log_buy_signal(session, report3)
    session.flush()

    # Resolve row3
    row3.actual_outcome = "YES"
    row3.pnl = 10.0
    session.flush()

    pending = get_pending_trades(session)
    assert len(pending) == 2
    condition_ids = {r.condition_id for r in pending}
    assert "0x001" in condition_ids
    assert "0x002" in condition_ids
    assert "0x003" not in condition_ids


def test_get_pending_trades_ordered_by_logged_at_desc(session):
    """get_pending_trades returns rows ordered by logged_at descending."""
    report1 = _make_report(condition_id="0x001")
    report2 = _make_report(condition_id="0x002")

    row1 = log_buy_signal(session, report1)
    row2 = log_buy_signal(session, report2)
    session.flush()

    # Force different timestamps
    row1.logged_at = datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc)
    row2.logged_at = datetime.datetime(2026, 2, 1, tzinfo=datetime.timezone.utc)
    session.flush()

    pending = get_pending_trades(session)
    assert len(pending) == 2
    # Newest first: row2 should be first
    assert pending[0].condition_id == "0x002"
    assert pending[1].condition_id == "0x001"


# ---------------------------------------------------------------------------
# Test 5: get_results_summary P&L calculation per trade
# ---------------------------------------------------------------------------


def test_get_results_summary_win_pnl(session):
    """Win trade: pnl = stake * (1/entry_price - 1)."""
    report = _make_report(market_price=0.60, recommendation="BUY_YES")
    row = log_buy_signal(session, report)
    session.flush()

    row.actual_outcome = "YES"
    session.flush()

    summary = get_results_summary(session)
    trade = summary["trades"][0]

    stake = row.quarter_kelly_stake
    expected_pnl = stake * (1.0 / 0.60 - 1.0)
    assert trade["pnl"] == pytest.approx(expected_pnl)


def test_get_results_summary_loss_pnl(session):
    """Loss trade: pnl = -stake."""
    report = _make_report(market_price=0.60, recommendation="BUY_YES")
    row = log_buy_signal(session, report)
    session.flush()

    row.actual_outcome = "NO"  # side=YES but outcome=NO → loss
    session.flush()

    summary = get_results_summary(session)
    trade = summary["trades"][0]

    stake = row.quarter_kelly_stake
    assert trade["pnl"] == pytest.approx(-stake)


# ---------------------------------------------------------------------------
# Test 6: get_results_summary totals
# ---------------------------------------------------------------------------


def test_get_results_summary_totals(session):
    """get_results_summary returns total_pnl, wins, losses, win_rate."""
    # Win trade: BUY_YES, outcome=YES
    report_win = _make_report(condition_id="0x001", market_price=0.60, recommendation="BUY_YES")
    row_win = log_buy_signal(session, report_win)
    session.flush()
    row_win.actual_outcome = "YES"

    # Loss trade: BUY_YES, outcome=NO
    report_loss = _make_report(condition_id="0x002", market_price=0.65, recommendation="BUY_YES")
    row_loss = log_buy_signal(session, report_loss)
    session.flush()
    row_loss.actual_outcome = "NO"

    # Pending trade (should NOT appear in results)
    report_pending = _make_report(condition_id="0x003")
    log_buy_signal(session, report_pending)
    session.flush()

    summary = get_results_summary(session)

    assert summary["wins"] == 1
    assert summary["losses"] == 1
    assert summary["win_rate"] == pytest.approx(0.5)

    stake_win = row_win.quarter_kelly_stake
    expected_win_pnl = stake_win * (1.0 / 0.60 - 1.0)
    stake_loss = row_loss.quarter_kelly_stake
    expected_total = expected_win_pnl - stake_loss
    assert summary["total_pnl"] == pytest.approx(expected_total)

    # trades list has 2 entries (resolved only)
    assert len(summary["trades"]) == 2


def test_get_results_summary_empty(session):
    """get_results_summary returns zeroed totals when no resolved trades."""
    summary = get_results_summary(session)
    assert summary["trades"] == []
    assert summary["total_pnl"] == pytest.approx(0.0)
    assert summary["wins"] == 0
    assert summary["losses"] == 0
    assert summary["win_rate"] == pytest.approx(0.0)


# ---------------------------------------------------------------------------
# Helper: pre-insert a PaperTradeLogRow directly (for resolve_trades tests)
# ---------------------------------------------------------------------------


def _insert_pending_trade(
    session: Session,
    condition_id: str = "0xabc",
    side: str = "YES",
    market_price: float = 0.60,
    stake: float = 37.5,
) -> PaperTradeLogRow:
    """Insert a bare pending trade row without going through log_buy_signal."""
    row = PaperTradeLogRow(
        condition_id=condition_id,
        market_question="Will X happen?",
        side=side,
        market_price_at_signal=market_price,
        fair_value_phase1=0.75,
        calibrated_prob_phase2=0.74,
        confidence="HIGH",
        recommendation="BUY_YES" if side == "YES" else "BUY_NO",
        edge=0.15,
        quarter_kelly_stake=stake,
        resolution_date=None,
        actual_outcome=None,
        pnl=None,
        resolved_at=None,
    )
    session.add(row)
    session.commit()
    return row


# ---------------------------------------------------------------------------
# Tests for resolve_trades (Plan 02 behaviors 1-6)
# ---------------------------------------------------------------------------


def _make_gamma_mock(fetch_side_effect) -> MagicMock:
    """Create a GammaClient mock using the try/finally pattern (not async context manager)."""
    mock_client = MagicMock()
    mock_client.fetch_market_by_condition = AsyncMock(side_effect=fetch_side_effect)
    mock_client.close = AsyncMock()
    return mock_client


@pytest.mark.asyncio
async def test_resolve_trades_win_case(session):
    """Test 1: resolve_trades updates actual_outcome and pnl for winning trade (side=YES, outcome=Yes)."""
    row = _insert_pending_trade(session, condition_id="0xwin", side="YES", market_price=0.60, stake=37.5)

    resolved_market = Market(condition_id="0xwin", question="Will X happen?", winning_outcome="Yes", active=False)
    mock_client = _make_gamma_mock(lambda cid: resolved_market)

    with patch("scout.clients.gamma.GammaClient", return_value=mock_client):
        count = await resolve_trades(session)

    session.refresh(row)
    assert count == 1
    assert row.actual_outcome == "YES"
    expected_pnl = 37.5 * (1.0 / 0.60 - 1.0)
    assert row.pnl == pytest.approx(expected_pnl)
    assert row.resolved_at is not None


@pytest.mark.asyncio
async def test_resolve_trades_loss_case(session):
    """Test 2: resolve_trades updates actual_outcome and pnl for losing trade (side=NO, outcome=Yes)."""
    row = _insert_pending_trade(session, condition_id="0xloss", side="NO", market_price=0.40, stake=25.0)

    resolved_market = Market(condition_id="0xloss", question="Will X happen?", winning_outcome="Yes", active=False)
    mock_client = _make_gamma_mock(lambda cid: resolved_market)

    with patch("scout.clients.gamma.GammaClient", return_value=mock_client):
        count = await resolve_trades(session)

    session.refresh(row)
    assert count == 1
    # winning_outcome "Yes" -> normalized "YES"; side="NO" != "YES" -> loss
    assert row.actual_outcome == "YES"
    assert row.pnl == pytest.approx(-25.0)


@pytest.mark.asyncio
async def test_resolve_trades_skips_active_market(session):
    """Test 3: resolve_trades skips trades where market.active=True (not yet resolved)."""
    row = _insert_pending_trade(session, condition_id="0xactive", side="YES", market_price=0.60)

    active_market = Market(condition_id="0xactive", question="Will X happen?", winning_outcome=None, active=True)
    mock_client = _make_gamma_mock(lambda cid: active_market)

    with patch("scout.clients.gamma.GammaClient", return_value=mock_client):
        count = await resolve_trades(session)

    session.refresh(row)
    assert count == 0
    assert row.actual_outcome is None
    assert row.pnl is None


@pytest.mark.asyncio
async def test_resolve_trades_skips_market_not_found(session):
    """Test 4: resolve_trades skips trades where GammaClient returns None (logs warning, no crash)."""
    row = _insert_pending_trade(session, condition_id="0xmissing", side="YES", market_price=0.60)

    mock_client = _make_gamma_mock(lambda cid: None)

    with patch("scout.clients.gamma.GammaClient", return_value=mock_client):
        count = await resolve_trades(session)

    session.refresh(row)
    assert count == 0
    assert row.actual_outcome is None


@pytest.mark.asyncio
async def test_resolve_trades_returns_count(session):
    """Test 5: resolve_trades returns count of newly resolved trades."""
    _insert_pending_trade(session, condition_id="0x001", side="YES", market_price=0.60)
    _insert_pending_trade(session, condition_id="0x002", side="NO", market_price=0.40)
    _insert_pending_trade(session, condition_id="0x003", side="YES", market_price=0.55)

    mapping = {
        "0x001": Market(condition_id="0x001", question="Will X happen?", winning_outcome="Yes", active=False),
        "0x002": Market(condition_id="0x002", question="Will X happen?", winning_outcome="No", active=False),
        "0x003": Market(condition_id="0x003", question="Will X happen?", winning_outcome=None, active=True),
    }
    mock_client = _make_gamma_mock(lambda cid: mapping.get(cid))

    with patch("scout.clients.gamma.GammaClient", return_value=mock_client):
        count = await resolve_trades(session)

    assert count == 2


@pytest.mark.asyncio
async def test_resolve_trades_pnl_formula(session):
    """Test 6: P&L formula — win: stake * (1/entry - 1), loss: -stake."""
    # Win: side=YES, entry=0.70, stake=30.0
    row_win = _insert_pending_trade(session, condition_id="0xformula_win", side="YES", market_price=0.70, stake=30.0)
    # Loss: side=YES, entry=0.65, stake=20.0
    row_loss = _insert_pending_trade(session, condition_id="0xformula_loss", side="YES", market_price=0.65, stake=20.0)

    mapping = {
        "0xformula_win": Market(condition_id="0xformula_win", question="Will X happen?", winning_outcome="Yes", active=False),
        "0xformula_loss": Market(condition_id="0xformula_loss", question="Will X happen?", winning_outcome="No", active=False),
    }
    mock_client = _make_gamma_mock(lambda cid: mapping.get(cid))

    with patch("scout.clients.gamma.GammaClient", return_value=mock_client):
        count = await resolve_trades(session)

    assert count == 2

    session.refresh(row_win)
    session.refresh(row_loss)

    expected_win_pnl = 30.0 * (1.0 / 0.70 - 1.0)
    assert row_win.pnl == pytest.approx(expected_win_pnl)
    assert row_loss.pnl == pytest.approx(-20.0)


# ---------------------------------------------------------------------------
# Tests for MAX_OPEN_POSITIONS cap (QUICK-10)
# ---------------------------------------------------------------------------


def _insert_open_trades(session: Session, count: int) -> None:
    """Insert N open (unresolved) paper trade rows directly into the session."""
    for i in range(count):
        row = PaperTradeLogRow(
            condition_id=f"0xopen{i:04d}",
            market_question=f"Open trade {i}",
            side="YES",
            market_price_at_signal=0.60,
            fair_value_phase1=0.75,
            calibrated_prob_phase2=0.74,
            confidence="HIGH",
            recommendation="BUY_YES",
            edge=0.15,
            quarter_kelly_stake=37.5,
            resolution_date=None,
            actual_outcome=None,
            pnl=None,
            resolved_at=None,  # open trade: resolved_at IS NULL
        )
        session.add(row)
    session.flush()


def test_max_open_positions_constant():
    """MAX_OPEN_POSITIONS constant equals 20."""
    assert MAX_OPEN_POSITIONS == 20


def test_open_positions_under_cap(session):
    """With 19 open trades, log_buy_signal succeeds and returns a PaperTradeLogRow."""
    _insert_open_trades(session, 19)
    report = _make_report(condition_id="0xnew")
    row = log_buy_signal(session, report)
    assert row is not None
    assert row.condition_id == "0xnew"


def test_open_positions_at_cap(session):
    """With 20 open trades (resolved_at IS NULL), log_buy_signal returns None."""
    _insert_open_trades(session, 20)
    report = _make_report(condition_id="0xblocked")
    result = log_buy_signal(session, report)
    assert result is None


def test_resolved_trades_dont_count(session):
    """25 total trades but all resolved (resolved_at IS NOT NULL) — new trade is logged."""
    # Insert 25 resolved trades
    for i in range(25):
        row = PaperTradeLogRow(
            condition_id=f"0xresolved{i:04d}",
            market_question=f"Resolved trade {i}",
            side="YES",
            market_price_at_signal=0.60,
            fair_value_phase1=0.75,
            calibrated_prob_phase2=0.74,
            confidence="HIGH",
            recommendation="BUY_YES",
            edge=0.15,
            quarter_kelly_stake=37.5,
            resolution_date=None,
            actual_outcome="YES",
            pnl=25.0,
            resolved_at=datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc),
        )
        session.add(row)
    session.flush()

    report = _make_report(condition_id="0xallowed")
    result = log_buy_signal(session, report)
    assert result is not None
    assert result.condition_id == "0xallowed"
