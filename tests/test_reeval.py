"""Tests for PositionReevalRow model and PositionReEvaluator class."""

from __future__ import annotations

import datetime
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session

from scout.db.models import (
    Base,
    MarketRow,
    PositionReevalRow,
    PositionRow,
    RecommendationRow,
    TradeRow,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def engine():
    """Create an in-memory SQLite engine with all tables."""
    eng = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(eng)
    return eng


@pytest.fixture()
def session(engine):
    """Provide a transactional session scoped to each test."""
    with Session(engine) as sess:
        yield sess


def _seed_market(session: Session, condition_id: str = "cond-1") -> MarketRow:
    market = MarketRow(
        condition_id=condition_id,
        question="Will X happen?",
        description="Test market description.",
        volume_24h=1000.0,
        liquidity=5000.0,
        end_date=datetime.datetime(2026, 12, 31, tzinfo=datetime.timezone.utc),
        active=True,
    )
    session.add(market)
    session.flush()
    return market


def _seed_position(session: Session, condition_id: str = "cond-1") -> PositionRow:
    """Seed a trade + open position."""
    rec = RecommendationRow(
        condition_id=condition_id,
        side="YES",
        ai_probability=65.0,
        market_price=0.50,
        edge=0.15,
        confidence="MEDIUM",
        reasoning="Initial analysis reasoning.",
        status="active",
    )
    session.add(rec)
    session.flush()

    trade = TradeRow(
        condition_id=condition_id,
        recommendation_id=rec.id,
        side="YES",
        entry_price=0.50,
        size_usd=100.0,
        shares=200.0,
        slippage=0.002,
    )
    session.add(trade)
    session.flush()

    position = PositionRow(
        condition_id=condition_id,
        trade_id=trade.id,
        side="YES",
        entry_price=0.50,
        current_price=0.52,
        shares=200.0,
        size_usd=100.0,
        unrealized_pnl=4.0,
        status="open",
    )
    session.add(position)
    session.flush()
    return position


# ---------------------------------------------------------------------------
# Task 1: PositionReevalRow model tests
# ---------------------------------------------------------------------------


def test_position_reeval_row_can_be_created_and_queried(session):
    """Test 1: PositionReevalRow can be created and queried from in-memory SQLite."""
    _seed_market(session)
    row = PositionReevalRow(
        condition_id="cond-1",
        original_probability=65.0,
        new_probability=70.0,
        probability_shift=5.0,
        reasoning="Updated reasoning after news.",
        news_summary="No significant news found.",
        material_change=False,
    )
    session.add(row)
    session.commit()

    fetched = session.query(PositionReevalRow).filter_by(condition_id="cond-1").first()
    assert fetched is not None
    assert fetched.new_probability == 70.0
    assert fetched.original_probability == 65.0


def test_position_reeval_row_has_all_required_columns(engine):
    """Test 2: PositionReevalRow has all required columns."""
    insp = inspect(engine)
    columns = {col["name"] for col in insp.get_columns("position_reevals")}
    required = {
        "id",
        "condition_id",
        "original_probability",
        "new_probability",
        "probability_shift",
        "reasoning",
        "news_summary",
        "material_change",
        "created_at",
    }
    missing = required - columns
    assert not missing, f"Missing columns: {missing}"


def test_position_reeval_row_condition_id_has_fk(engine):
    """Test 3: condition_id has ForeignKey to markets.condition_id."""
    insp = inspect(engine)
    fks = insp.get_foreign_keys("position_reevals")
    fk_columns = {fk["constrained_columns"][0] for fk in fks}
    assert "condition_id" in fk_columns, "condition_id should have a ForeignKey"
    # Verify it points to markets
    markets_fk = [fk for fk in fks if "condition_id" in fk["constrained_columns"]]
    assert markets_fk[0]["referred_table"] == "markets"


def test_position_reeval_row_created_at_defaults_to_now(session):
    """Test created_at defaults to current UTC time."""
    _seed_market(session)
    before = datetime.datetime.now(datetime.timezone.utc)
    row = PositionReevalRow(
        condition_id="cond-1",
        original_probability=60.0,
        new_probability=60.0,
        probability_shift=0.0,
        reasoning="No change.",
        news_summary="No news.",
        material_change=False,
    )
    session.add(row)
    session.commit()
    after = datetime.datetime.now(datetime.timezone.utc)

    # created_at should be between before and after
    created = row.created_at
    if created.tzinfo is None:
        created = created.replace(tzinfo=datetime.timezone.utc)
    assert before <= created <= after


# ---------------------------------------------------------------------------
# Task 2: PositionReEvaluator tests
# ---------------------------------------------------------------------------


@pytest.fixture()
def seeded_session(session):
    """Session with market + open position + recommendation seeded."""
    _seed_market(session)
    _seed_position(session)
    return session


@pytest.mark.asyncio
async def test_evaluate_position_calls_invoke_with_question_and_probability(seeded_session):
    """Test 1: evaluate_position() calls _invoke_reeval with a prompt containing
    original_probability and question."""
    from scout.analysis.reeval import PositionReEvaluator

    evaluator = PositionReEvaluator(session=seeded_session)

    mock_result = {
        "probability": 70,
        "confidence": "MEDIUM",
        "reasoning": "Updated reasoning.",
        "risks": ["risk1"],
        "recommended_side": "YES",
        "news_summary": "Some news found.",
    }

    position = seeded_session.query(PositionRow).filter_by(status="open").first()

    with patch.object(evaluator, "_invoke_reeval", new_callable=AsyncMock) as mock_invoke:
        mock_invoke.return_value = mock_result
        result = await evaluator.evaluate_position(position)

    assert mock_invoke.called
    call_args = mock_invoke.call_args[0][0]  # first positional arg = prompt
    assert "Will X happen?" in call_args
    assert "65" in call_args  # original probability


@pytest.mark.asyncio
async def test_evaluate_position_inserts_reeval_row_with_correct_shift(seeded_session):
    """Test 2: evaluate_position() inserts PositionReevalRow with correct probability_shift."""
    from scout.analysis.reeval import PositionReEvaluator

    evaluator = PositionReEvaluator(session=seeded_session)

    mock_result = {
        "probability": 75,
        "confidence": "HIGH",
        "reasoning": "Good news found.",
        "risks": [],
        "recommended_side": "YES",
        "news_summary": "Major positive development.",
    }

    position = seeded_session.query(PositionRow).filter_by(status="open").first()

    with patch.object(evaluator, "_invoke_reeval", new_callable=AsyncMock) as mock_invoke:
        mock_invoke.return_value = mock_result
        result = await evaluator.evaluate_position(position)

    assert result is not None
    assert result.new_probability == 75
    assert result.original_probability == 65.0
    assert result.probability_shift == pytest.approx(10.0)

    # Verify DB row was inserted
    db_row = seeded_session.query(PositionReevalRow).filter_by(condition_id="cond-1").first()
    assert db_row is not None
    assert db_row.probability_shift == pytest.approx(10.0)


@pytest.mark.asyncio
async def test_material_change_true_when_shift_greater_than_10(seeded_session):
    """Test 3: material_change is True when abs(probability_shift) > 10."""
    from scout.analysis.reeval import PositionReEvaluator

    evaluator = PositionReEvaluator(session=seeded_session)
    mock_result = {
        "probability": 80,  # shift = 15, > 10
        "confidence": "HIGH",
        "reasoning": "Big shift.",
        "risks": [],
        "recommended_side": "YES",
        "news_summary": "Major news.",
    }

    position = seeded_session.query(PositionRow).filter_by(status="open").first()

    with patch.object(evaluator, "_invoke_reeval", new_callable=AsyncMock) as mock_invoke:
        mock_invoke.return_value = mock_result
        result = await evaluator.evaluate_position(position)

    assert result is not None
    assert result.material_change is True

    db_row = seeded_session.query(PositionReevalRow).filter_by(condition_id="cond-1").first()
    assert db_row.material_change is True


@pytest.mark.asyncio
async def test_material_change_false_when_shift_not_greater_than_10(seeded_session):
    """Test 4: material_change is False when abs(probability_shift) <= 10."""
    from scout.analysis.reeval import PositionReEvaluator

    evaluator = PositionReEvaluator(session=seeded_session)
    mock_result = {
        "probability": 68,  # shift = 3, <= 10
        "confidence": "LOW",
        "reasoning": "Small shift.",
        "risks": [],
        "recommended_side": "YES",
        "news_summary": "No significant news.",
    }

    position = seeded_session.query(PositionRow).filter_by(status="open").first()

    with patch.object(evaluator, "_invoke_reeval", new_callable=AsyncMock) as mock_invoke:
        mock_invoke.return_value = mock_result
        result = await evaluator.evaluate_position(position)

    assert result is not None
    assert result.material_change is False

    db_row = seeded_session.query(PositionReevalRow).filter_by(condition_id="cond-1").first()
    assert db_row.material_change is False


@pytest.mark.asyncio
async def test_evaluate_all_open_processes_all_open_positions(session):
    """Test 5: evaluate_all_open() processes all open positions and returns list of ReevalResult."""
    from scout.analysis.reeval import PositionReEvaluator

    # Seed two markets and two open positions
    _seed_market(session, "cond-A")
    _seed_market(session, "cond-B")
    _seed_position(session, "cond-A")
    _seed_position(session, "cond-B")

    evaluator = PositionReEvaluator(session=session)

    mock_result = {
        "probability": 70,
        "confidence": "MEDIUM",
        "reasoning": "Updated.",
        "risks": [],
        "recommended_side": "YES",
        "news_summary": "Some news.",
    }

    with patch.object(evaluator, "_invoke_reeval", new_callable=AsyncMock) as mock_invoke:
        mock_invoke.return_value = mock_result
        results = await evaluator.evaluate_all_open()

    assert len(results) == 2
    assert mock_invoke.call_count == 2


@pytest.mark.asyncio
async def test_evaluate_position_skips_on_claude_error(seeded_session, caplog):
    """Test 6: When ClaudeRunner returns None (error), position is skipped with warning log."""
    from scout.analysis.reeval import PositionReEvaluator

    evaluator = PositionReEvaluator(session=seeded_session)
    position = seeded_session.query(PositionRow).filter_by(status="open").first()

    with patch.object(evaluator, "_invoke_reeval", new_callable=AsyncMock) as mock_invoke:
        mock_invoke.return_value = None
        result = await evaluator.evaluate_position(position)

    assert result is None
    # No DB row should be created
    db_row = seeded_session.query(PositionReevalRow).filter_by(condition_id="cond-1").first()
    assert db_row is None


@pytest.mark.asyncio
async def test_news_summary_stored_in_reeval_row(seeded_session):
    """Test 7: news_summary from Claude response is stored in PositionReevalRow."""
    from scout.analysis.reeval import PositionReEvaluator

    evaluator = PositionReEvaluator(session=seeded_session)
    mock_result = {
        "probability": 65,
        "confidence": "MEDIUM",
        "reasoning": "No change.",
        "risks": [],
        "recommended_side": "YES",
        "news_summary": "Specific news: nothing changed since last check.",
    }

    position = seeded_session.query(PositionRow).filter_by(status="open").first()

    with patch.object(evaluator, "_invoke_reeval", new_callable=AsyncMock) as mock_invoke:
        mock_invoke.return_value = mock_result
        result = await evaluator.evaluate_position(position)

    db_row = seeded_session.query(PositionReevalRow).filter_by(condition_id="cond-1").first()
    assert db_row is not None
    assert db_row.news_summary == "Specific news: nothing changed since last check."


# ---------------------------------------------------------------------------
# Plan 13-02: evaluate_all_open notification integration tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_evaluate_all_open_sends_alert_for_material_change(session):
    """Test 4: evaluate_all_open sends Telegram alert for results where material_change=True."""
    from unittest.mock import MagicMock

    from scout.analysis.reeval import PositionReEvaluator
    from scout.notifications.telegram import TelegramNotifier

    _seed_market(session, "cond-mat")
    _seed_position(session, "cond-mat")

    evaluator = PositionReEvaluator(session=session)

    # Material change: shift = 15 (> 10)
    mock_result = {
        "probability": 80,
        "confidence": "HIGH",
        "reasoning": "Big shift.",
        "risks": [],
        "recommended_side": "YES",
        "news_summary": "Major news event.",
    }

    notifier = MagicMock(spec=TelegramNotifier)
    notifier.send_reeval_alert = AsyncMock(return_value=True)

    with patch.object(evaluator, "_invoke_reeval", new_callable=AsyncMock) as mock_invoke:
        mock_invoke.return_value = mock_result
        results = await evaluator.evaluate_all_open(notifier=notifier)

    assert len(results) == 1
    assert results[0].material_change is True
    notifier.send_reeval_alert.assert_called_once()


@pytest.mark.asyncio
async def test_evaluate_all_open_no_alert_for_non_material_change(session):
    """Test 5: evaluate_all_open does NOT send Telegram alert for results where material_change=False."""
    from unittest.mock import MagicMock

    from scout.analysis.reeval import PositionReEvaluator
    from scout.notifications.telegram import TelegramNotifier

    _seed_market(session, "cond-nomat")
    _seed_position(session, "cond-nomat")

    evaluator = PositionReEvaluator(session=session)

    # Non-material change: shift = 3 (<= 10)
    mock_result = {
        "probability": 68,
        "confidence": "LOW",
        "reasoning": "Small shift.",
        "risks": [],
        "recommended_side": "YES",
        "news_summary": "No significant news.",
    }

    notifier = MagicMock(spec=TelegramNotifier)
    notifier.send_reeval_alert = AsyncMock(return_value=True)

    with patch.object(evaluator, "_invoke_reeval", new_callable=AsyncMock) as mock_invoke:
        mock_invoke.return_value = mock_result
        results = await evaluator.evaluate_all_open(notifier=notifier)

    assert len(results) == 1
    assert results[0].material_change is False
    notifier.send_reeval_alert.assert_not_called()


@pytest.mark.asyncio
async def test_evaluate_all_open_alert_failure_is_non_fatal(session, caplog):
    """Test 6: Telegram alert failure does not crash evaluate_all_open (non-fatal, logged)."""
    from unittest.mock import MagicMock

    from scout.analysis.reeval import PositionReEvaluator
    from scout.notifications.telegram import TelegramNotifier

    _seed_market(session, "cond-fail")
    _seed_position(session, "cond-fail")

    evaluator = PositionReEvaluator(session=session)

    # Material change
    mock_result = {
        "probability": 82,
        "confidence": "HIGH",
        "reasoning": "Major change.",
        "risks": [],
        "recommended_side": "YES",
        "news_summary": "Breaking news.",
    }

    notifier = MagicMock(spec=TelegramNotifier)
    notifier.send_reeval_alert = AsyncMock(side_effect=Exception("Telegram is down"))

    with patch.object(evaluator, "_invoke_reeval", new_callable=AsyncMock) as mock_invoke:
        mock_invoke.return_value = mock_result
        # Should not raise despite notifier failure
        results = await evaluator.evaluate_all_open(notifier=notifier)

    # Results still returned despite alert failure
    assert len(results) == 1
    assert results[0].material_change is True
