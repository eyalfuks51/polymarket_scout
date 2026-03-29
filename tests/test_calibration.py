"""Tests for CalibrationTracker: fill_outcome and compute_buckets."""

from __future__ import annotations

import datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from scout.db.models import Base, CalibrationLogRow, MarketRow
from scout.trading.calibration import CalibrationBucket, CalibrationTracker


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


def _seed_market(session: Session, condition_id: str) -> None:
    market = MarketRow(
        condition_id=condition_id,
        question=f"Market {condition_id}",
        description="desc",
        volume_24h=1000.0,
        liquidity=5000.0,
        end_date=datetime.datetime(2026, 12, 31, tzinfo=datetime.timezone.utc),
        active=True,
    )
    session.add(market)
    session.flush()


def _seed_cal_log(
    session: Session,
    condition_id: str,
    ai_probability: float,
    actual_outcome: float | None = None,
    market_price: float = 0.55,
) -> CalibrationLogRow:
    row = CalibrationLogRow(
        condition_id=condition_id,
        ai_probability=ai_probability,
        market_price_at_prediction=market_price,
        actual_outcome=actual_outcome,
        resolved_at=datetime.datetime(2026, 2, 1, tzinfo=datetime.timezone.utc)
        if actual_outcome is not None
        else None,
    )
    session.add(row)
    session.flush()
    return row


_NOW = datetime.datetime(2026, 3, 1, 12, 0, 0, tzinfo=datetime.timezone.utc)


# ---------------------------------------------------------------------------
# fill_outcome tests
# ---------------------------------------------------------------------------

def test_fill_outcome_updates_null_rows(session):
    """fill_outcome updates all NULL actual_outcome rows for condition_id."""
    _seed_market(session, "cond1")
    _seed_cal_log(session, "cond1", ai_probability=65.0, actual_outcome=None)
    _seed_cal_log(session, "cond1", ai_probability=70.0, actual_outcome=None)
    session.commit()

    tracker = CalibrationTracker(session)
    count = tracker.fill_outcome("cond1", 1.0, _NOW)

    assert count == 2
    rows = session.query(CalibrationLogRow).filter_by(condition_id="cond1").all()
    for row in rows:
        assert abs(row.actual_outcome - 1.0) < 1e-6
        # SQLite strips timezone info on round-trip; compare naive timestamps
        assert row.resolved_at is not None
        assert row.resolved_at.replace(tzinfo=None) == _NOW.replace(tzinfo=None)


def test_fill_outcome_yes_resolved(session):
    """fill_outcome with 1.0 marks YES resolution."""
    _seed_market(session, "cond2")
    _seed_cal_log(session, "cond2", ai_probability=75.0)
    session.commit()

    tracker = CalibrationTracker(session)
    tracker.fill_outcome("cond2", 1.0, _NOW)

    row = session.query(CalibrationLogRow).filter_by(condition_id="cond2").one()
    assert abs(row.actual_outcome - 1.0) < 1e-6


def test_fill_outcome_no_resolved(session):
    """fill_outcome with 0.0 marks NO resolution."""
    _seed_market(session, "cond3")
    _seed_cal_log(session, "cond3", ai_probability=30.0)
    session.commit()

    tracker = CalibrationTracker(session)
    tracker.fill_outcome("cond3", 0.0, _NOW)

    row = session.query(CalibrationLogRow).filter_by(condition_id="cond3").one()
    assert abs(row.actual_outcome - 0.0) < 1e-6


def test_fill_outcome_does_not_overwrite_existing(session):
    """fill_outcome skips rows already having actual_outcome set."""
    _seed_market(session, "cond4")
    _seed_cal_log(session, "cond4", ai_probability=55.0, actual_outcome=1.0)
    session.commit()

    tracker = CalibrationTracker(session)
    count = tracker.fill_outcome("cond4", 0.0, _NOW)

    assert count == 0  # nothing updated
    row = session.query(CalibrationLogRow).filter_by(condition_id="cond4").one()
    assert abs(row.actual_outcome - 1.0) < 1e-6  # still 1.0


def test_fill_outcome_returns_count(session):
    """fill_outcome returns the correct count of updated rows."""
    _seed_market(session, "cond5")
    _seed_cal_log(session, "cond5", ai_probability=60.0)
    _seed_cal_log(session, "cond5", ai_probability=65.0)
    _seed_cal_log(session, "cond5", ai_probability=70.0)
    session.commit()

    tracker = CalibrationTracker(session)
    count = tracker.fill_outcome("cond5", 1.0, _NOW)
    assert count == 3


def test_fill_outcome_does_not_affect_other_conditions(session):
    """fill_outcome only updates the specified condition_id."""
    _seed_market(session, "cond6")
    _seed_market(session, "cond7")
    _seed_cal_log(session, "cond6", ai_probability=50.0)
    _seed_cal_log(session, "cond7", ai_probability=50.0)
    session.commit()

    tracker = CalibrationTracker(session)
    tracker.fill_outcome("cond6", 1.0, _NOW)

    row7 = session.query(CalibrationLogRow).filter_by(condition_id="cond7").one()
    assert row7.actual_outcome is None  # untouched


# ---------------------------------------------------------------------------
# compute_buckets tests
# ---------------------------------------------------------------------------

def test_compute_buckets_empty_when_no_resolved(session):
    """compute_buckets returns [] when no rows have actual_outcome."""
    _seed_market(session, "cond10")
    _seed_cal_log(session, "cond10", ai_probability=60.0)
    session.commit()

    tracker = CalibrationTracker(session)
    buckets = tracker.compute_buckets()
    assert buckets == []


def test_compute_buckets_single_bucket(session):
    """compute_buckets returns one bucket for a single resolved prediction."""
    _seed_market(session, "cond11")
    _seed_cal_log(session, "cond11", ai_probability=65.0, actual_outcome=1.0)
    session.commit()

    tracker = CalibrationTracker(session)
    buckets = tracker.compute_buckets()

    assert len(buckets) == 1
    b = buckets[0]
    assert isinstance(b, CalibrationBucket)
    assert b.label == "60-70"
    assert b.count == 1
    assert abs(b.avg_predicted - 65.0) < 1e-6
    assert abs(b.avg_actual - 1.0) < 1e-6
    # calibration_error = 65/100 - 1.0 = -0.35 (underconfident)
    assert abs(b.calibration_error - (0.65 - 1.0)) < 1e-6


def test_compute_buckets_overconfident(session):
    """calibration_error is positive when avg_predicted > avg_actual (overconfident)."""
    _seed_market(session, "cond12")
    _seed_cal_log(session, "cond12", ai_probability=80.0, actual_outcome=0.0)
    session.commit()

    tracker = CalibrationTracker(session)
    buckets = tracker.compute_buckets()

    b = buckets[0]
    # calibration_error = 0.80 - 0.0 = 0.80 (very overconfident)
    assert b.calibration_error > 0


def test_compute_buckets_underconfident(session):
    """calibration_error is negative when avg_predicted < avg_actual (underconfident)."""
    _seed_market(session, "cond13")
    _seed_cal_log(session, "cond13", ai_probability=30.0, actual_outcome=1.0)
    session.commit()

    tracker = CalibrationTracker(session)
    buckets = tracker.compute_buckets()

    b = buckets[0]
    # calibration_error = 0.30 - 1.0 = -0.70 (underconfident)
    assert b.calibration_error < 0


def test_compute_buckets_multiple_buckets(session):
    """compute_buckets returns separate buckets for different probability ranges."""
    _seed_market(session, "cond14")
    _seed_cal_log(session, "cond14", ai_probability=25.0, actual_outcome=0.0)
    _seed_cal_log(session, "cond14", ai_probability=75.0, actual_outcome=1.0)
    session.commit()

    tracker = CalibrationTracker(session)
    buckets = tracker.compute_buckets()

    assert len(buckets) == 2
    labels = [b.label for b in buckets]
    assert "20-30" in labels
    assert "70-80" in labels


def test_compute_buckets_averages_within_bucket(session):
    """compute_buckets correctly averages multiple predictions in same bucket."""
    _seed_market(session, "cond15")
    _seed_cal_log(session, "cond15", ai_probability=61.0, actual_outcome=1.0)
    _seed_cal_log(session, "cond15", ai_probability=69.0, actual_outcome=0.0)
    session.commit()

    tracker = CalibrationTracker(session)
    buckets = tracker.compute_buckets()

    assert len(buckets) == 1
    b = buckets[0]
    assert b.count == 2
    assert abs(b.avg_predicted - 65.0) < 1e-6  # (61+69)/2
    assert abs(b.avg_actual - 0.5) < 1e-6      # (1.0+0.0)/2
    # calibration_error = 0.65 - 0.5 = 0.15
    assert abs(b.calibration_error - 0.15) < 1e-6


def test_compute_buckets_omits_empty_buckets(session):
    """compute_buckets does not include buckets with no predictions."""
    _seed_market(session, "cond16")
    _seed_cal_log(session, "cond16", ai_probability=50.0, actual_outcome=1.0)
    session.commit()

    tracker = CalibrationTracker(session)
    buckets = tracker.compute_buckets()

    # Only the 50-60 bucket should exist
    assert len(buckets) == 1
    assert buckets[0].label == "50-60"


def test_compute_buckets_100_goes_to_90_bucket(session):
    """ai_probability=100 goes into the 90-100 bucket."""
    _seed_market(session, "cond17")
    _seed_cal_log(session, "cond17", ai_probability=100.0, actual_outcome=1.0)
    session.commit()

    tracker = CalibrationTracker(session)
    buckets = tracker.compute_buckets()

    assert len(buckets) == 1
    assert buckets[0].label == "90-100"


def test_compute_buckets_sorted(session):
    """compute_buckets returns buckets in ascending order."""
    _seed_market(session, "cond18")
    _seed_cal_log(session, "cond18", ai_probability=85.0, actual_outcome=1.0)
    _seed_cal_log(session, "cond18", ai_probability=35.0, actual_outcome=0.0)
    _seed_cal_log(session, "cond18", ai_probability=55.0, actual_outcome=1.0)
    session.commit()

    tracker = CalibrationTracker(session)
    buckets = tracker.compute_buckets()

    labels = [b.label for b in buckets]
    assert labels == sorted(labels)


def test_compute_buckets_calibration_error_formula(session):
    """calibration_error = avg_predicted/100 - avg_actual."""
    _seed_market(session, "cond19")
    _seed_cal_log(session, "cond19", ai_probability=70.0, actual_outcome=0.6)
    session.commit()

    tracker = CalibrationTracker(session)
    buckets = tracker.compute_buckets()

    b = buckets[0]
    expected_error = (70.0 / 100.0) - 0.6
    assert abs(b.calibration_error - expected_error) < 1e-6
