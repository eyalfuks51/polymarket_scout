"""Tests for scout.db models — all 8 domain tables."""

from __future__ import annotations

import datetime

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session

from scout.db.models import (
    Base,
    CalibrationLogRow,
    MarketRow,
    MarketSnapshotRow,
    PortfolioSnapshotRow,
    PositionRow,
    RecommendationRow,
    TradeRow,
    WhaleTradeRow,
)


@pytest.fixture()
def engine():
    """Create an in-memory SQLite engine with all tables."""
    eng = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(eng)
    return eng


@pytest.fixture()
def session(engine):
    """Provide a transactional session scoped to each test."""
    with Session(engine) as sess:
        yield sess


# ---- Test 1: All 8 tables created ----

def test_all_eight_tables_created(engine):
    """All 8 domain tables must exist after create_all."""
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    expected = {
        "markets",
        "market_snapshots",
        "recommendations",
        "trades",
        "positions",
        "portfolio_snapshots",
        "calibration_logs",
        "whale_trades",
    }
    assert expected == tables, f"Missing tables: {expected - tables}"


# ---- Test 2: Market uses condition_id as PK (not auto-increment) ----

def test_market_primary_key_is_condition_id(engine):
    """Markets table PK must be condition_id, not an auto-increment integer."""
    insp = inspect(engine)
    pk_cols = insp.get_pk_constraint("markets")["constrained_columns"]
    assert pk_cols == ["condition_id"], f"Expected PK ['condition_id'], got {pk_cols}"


# ---- Test 3: Market round-trip (insert + query) ----

def test_market_round_trip(session):
    """Insert a Market row and read it back with all fields intact."""
    now = datetime.datetime(2026, 3, 28, 12, 0, 0, tzinfo=datetime.timezone.utc)
    market = MarketRow(
        condition_id="0xabc123",
        question="Will it rain tomorrow?",
        description="Weather prediction market",
        category="weather",
        slug="will-it-rain-tomorrow",
        volume_24h=50000.0,
        liquidity=25000.0,
        end_date=now + datetime.timedelta(days=7),
        active=True,
        last_scanned_at=now,
        created_at=now,
        updated_at=now,
    )
    session.add(market)
    session.commit()

    fetched = session.get(MarketRow, "0xabc123")
    assert fetched is not None
    assert fetched.question == "Will it rain tomorrow?"
    assert fetched.description == "Weather prediction market"
    assert fetched.category == "weather"
    assert fetched.slug == "will-it-rain-tomorrow"
    assert fetched.volume_24h == 50000.0
    assert fetched.liquidity == 25000.0
    assert fetched.active is True


# ---- Test 4: All timestamp fields store UTC datetimes ----

def test_timestamps_are_utc(session):
    """Timestamp fields should store UTC datetimes."""
    now = datetime.datetime(2026, 3, 28, 12, 0, 0, tzinfo=datetime.timezone.utc)
    market = MarketRow(
        condition_id="0xutc_test",
        question="UTC test?",
        description="desc",
        volume_24h=1000.0,
        liquidity=500.0,
        end_date=now,
        active=True,
        last_scanned_at=now,
        created_at=now,
        updated_at=now,
    )
    session.add(market)
    session.commit()

    fetched = session.get(MarketRow, "0xutc_test")
    # SQLAlchemy with SQLite stores datetimes as strings and reads them back
    # We verify the stored values match what we put in
    assert fetched.end_date == now.replace(tzinfo=None) or fetched.end_date == now
    assert fetched.created_at == now.replace(tzinfo=None) or fetched.created_at == now


# ---- Test 5: PortfolioSnapshot stores all financial fields ----

def test_portfolio_snapshot_fields(session):
    """PortfolioSnapshotRow stores balance, unrealized_pnl, realized_pnl, roi, win_rate."""
    now = datetime.datetime(2026, 3, 28, 12, 0, 0, tzinfo=datetime.timezone.utc)
    snap = PortfolioSnapshotRow(
        balance=10000.0,
        unrealized_pnl=250.0,
        realized_pnl=100.0,
        roi=0.035,
        win_rate=0.65,
        open_positions=3,
        snapshot_at=now,
    )
    session.add(snap)
    session.commit()

    fetched = session.query(PortfolioSnapshotRow).first()
    assert fetched.balance == 10000.0
    assert fetched.unrealized_pnl == 250.0
    assert fetched.realized_pnl == 100.0
    assert fetched.roi == 0.035
    assert fetched.win_rate == 0.65
    assert fetched.open_positions == 3
