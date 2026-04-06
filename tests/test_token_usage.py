"""Tests for token usage tracking: model, helper, and API endpoint."""

from __future__ import annotations

import datetime

import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session

from scout.db.models import Base, TokenUsageLogRow
from scout.db.queries import log_token_usage


@pytest.fixture()
def engine():
    eng = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(eng)
    return eng


@pytest.fixture()
def session(engine):
    with Session(engine) as sess:
        yield sess


def test_token_usage_logs_table_exists(engine):
    """token_usage_logs table must be created by Base.metadata.create_all."""
    tables = set(inspect(engine).get_table_names())
    assert "token_usage_logs" in tables


def test_token_usage_log_row_insert(session):
    """TokenUsageLogRow must insert and be retrievable."""
    now = datetime.datetime(2026, 4, 6, 12, 0, 0)
    row = TokenUsageLogRow(
        run_id="run-abc",
        pipeline="v2",
        agent="bear",
        input_tokens=4200,
        output_tokens=1800,
        markets_analyzed=5,
        logged_at=now,
    )
    session.add(row)
    session.commit()

    fetched = session.query(TokenUsageLogRow).filter_by(run_id="run-abc").all()
    assert len(fetched) == 1
    assert fetched[0].agent == "bear"
    assert fetched[0].input_tokens == 4200
    assert fetched[0].output_tokens == 1800
    assert fetched[0].markets_analyzed == 5


def test_log_token_usage_inserts_one_row_per_agent(session):
    """log_token_usage must insert one TokenUsageLogRow per agent tuple."""
    log_token_usage(
        session=session,
        run_id="run-xyz",
        pipeline="v2",
        agents=[
            ("bear", 4200, 1800),
            ("bull", 4100, 1750),
            ("calibrator", 3900, 1200),
        ],
        markets_analyzed=3,
    )
    session.commit()

    rows = session.query(TokenUsageLogRow).filter_by(run_id="run-xyz").all()
    assert len(rows) == 3
    agents = {r.agent for r in rows}
    assert agents == {"bear", "bull", "calibrator"}
    for row in rows:
        assert row.pipeline == "v2"
        assert row.markets_analyzed == 3
        assert row.logged_at is not None


def test_log_token_usage_v1_tier_names(session):
    """log_token_usage works with v1 tier1/tier2 agent names."""
    log_token_usage(
        session=session,
        run_id="run-v1",
        pipeline="v1",
        agents=[
            ("tier1", 8000, 3000),
            ("tier2", 2000, 500),
        ],
        markets_analyzed=10,
    )
    session.commit()

    rows = session.query(TokenUsageLogRow).filter_by(run_id="run-v1").all()
    assert len(rows) == 2
    assert {r.agent for r in rows} == {"tier1", "tier2"}
