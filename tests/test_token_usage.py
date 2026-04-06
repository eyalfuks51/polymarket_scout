"""Tests for token usage tracking: model, helper, and API endpoint."""

from __future__ import annotations

import datetime

import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session

from scout.db.models import Base, TokenUsageLogRow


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
