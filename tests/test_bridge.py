"""Integration tests for CLI bridge commands (RED phase)."""

from __future__ import annotations

import datetime
import json

import pytest
from click.testing import CliRunner
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from scout.cli.bridge import cli, get_candidates_from_db, upsert_recommendations
from scout.db.engine import init_db
from scout.db.models import Base, MarketRow, MarketSnapshotRow, RecommendationRow


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


@pytest.fixture()
def engine():
    """In-memory SQLite engine with all tables created."""
    eng = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(eng)
    return eng


@pytest.fixture()
def session(engine):
    """Session bound to in-memory engine."""
    with Session(engine) as sess:
        yield sess


@pytest.fixture()
def seeded_session(session):
    """Session with one active market and one snapshot seeded."""
    market = MarketRow(
        condition_id="cond-001",
        question="Will X happen?",
        description="Details about X.",
        category="politics",
        slug="will-x-happen",
        volume_24h=15_000.0,
        liquidity=8_000.0,
        end_date=_utcnow() + datetime.timedelta(days=3),
        active=True,
    )
    session.add(market)
    session.flush()

    snapshot = MarketSnapshotRow(
        condition_id="cond-001",
        yes_price=0.65,
        no_price=0.35,
        volume_24h=15_000.0,
        liquidity=8_000.0,
        scanned_at=_utcnow(),
    )
    session.add(snapshot)
    session.commit()
    return session


@pytest.fixture()
def seeded_session_two_markets(session):
    """Session with two active markets and snapshots."""
    for i in range(2):
        market = MarketRow(
            condition_id=f"cond-{i:03d}",
            question=f"Question {i}?",
            description=f"Description {i}.",
            category="sports",
            slug=f"question-{i}",
            volume_24h=12_000.0,
            liquidity=6_000.0,
            end_date=_utcnow() + datetime.timedelta(days=5),
            active=True,
        )
        session.add(market)
    session.flush()

    for i in range(2):
        snapshot = MarketSnapshotRow(
            condition_id=f"cond-{i:03d}",
            yes_price=0.50,
            no_price=0.50,
            volume_24h=12_000.0,
            liquidity=6_000.0,
            scanned_at=_utcnow(),
        )
        session.add(snapshot)
    session.commit()
    return session


class TestGetCandidatesFromDb:
    def test_returns_list(self, seeded_session):
        result = get_candidates_from_db(seeded_session)
        assert isinstance(result, list)

    def test_returns_one_market(self, seeded_session):
        result = get_candidates_from_db(seeded_session)
        assert len(result) == 1

    def test_required_fields_present(self, seeded_session):
        candidates = get_candidates_from_db(seeded_session)
        c = candidates[0]
        assert "condition_id" in c
        assert "question" in c
        assert "description" in c
        assert "hours_to_expiry" in c
        assert "category" in c
        assert "slug" in c
        assert "yes_price" in c
        assert "no_price" in c
        assert "volume_24h" in c
        assert "liquidity" in c

    def test_correct_values(self, seeded_session):
        candidates = get_candidates_from_db(seeded_session)
        c = candidates[0]
        assert c["condition_id"] == "cond-001"
        assert c["question"] == "Will X happen?"
        assert c["yes_price"] == 0.65
        assert c["no_price"] == 0.35
        assert c["hours_to_expiry"] > 0

    def test_hours_to_expiry_positive(self, seeded_session):
        candidates = get_candidates_from_db(seeded_session)
        assert candidates[0]["hours_to_expiry"] > 0

    def test_limit_applied(self, seeded_session_two_markets):
        result = get_candidates_from_db(seeded_session_two_markets, limit=1)
        assert len(result) <= 1

    def test_inactive_market_excluded(self, session):
        market = MarketRow(
            condition_id="inactive-001",
            question="Inactive?",
            description="Inactive market.",
            category=None,
            slug=None,
            volume_24h=10_000.0,
            liquidity=5_000.0,
            end_date=_utcnow() + datetime.timedelta(days=2),
            active=False,
        )
        session.add(market)
        session.commit()
        result = get_candidates_from_db(session)
        assert all(c["condition_id"] != "inactive-001" for c in result)


class TestUpsertRecommendations:
    def _make_market(self, session, cid="cond-001"):
        market = MarketRow(
            condition_id=cid,
            question="Q?",
            description="D.",
            category=None,
            slug=None,
            volume_24h=10_000.0,
            liquidity=5_000.0,
            end_date=_utcnow() + datetime.timedelta(days=2),
            active=True,
        )
        session.add(market)
        session.commit()

    def test_inserts_recommendation(self, session):
        self._make_market(session)
        recs = [
            {
                "condition_id": "cond-001",
                "side": "YES",
                "ai_probability": 0.72,
                "market_price": 0.60,
                "edge": 0.118,
                "confidence": "HIGH",
                "reasoning": "Strong fundamentals.",
                "composite_score": 0.85,
            }
        ]
        count = upsert_recommendations(session, recs)
        assert count == 1
        rows = session.query(RecommendationRow).all()
        assert len(rows) == 1

    def test_skips_low_confidence(self, session):
        self._make_market(session)
        recs = [
            {
                "condition_id": "cond-001",
                "side": "YES",
                "ai_probability": 0.55,
                "market_price": 0.50,
                "edge": 0.048,
                "confidence": "LOW",
                "reasoning": "Weak signal.",
                "composite_score": None,
            }
        ]
        count = upsert_recommendations(session, recs)
        assert count == 0
        rows = session.query(RecommendationRow).all()
        assert len(rows) == 0

    def test_upsert_updates_existing_active(self, session):
        """Inserting a second rec for same condition_id updates, not duplicates."""
        self._make_market(session)
        rec = {
            "condition_id": "cond-001",
            "side": "YES",
            "ai_probability": 0.70,
            "market_price": 0.60,
            "edge": 0.098,
            "confidence": "HIGH",
            "reasoning": "First analysis.",
            "composite_score": 0.80,
        }
        upsert_recommendations(session, [rec])

        # Now upsert again with updated reasoning
        rec_updated = dict(rec)
        rec_updated["reasoning"] = "Updated analysis."
        rec_updated["edge"] = 0.10
        upsert_recommendations(session, [rec_updated])

        rows = session.query(RecommendationRow).filter_by(status="active").all()
        assert len(rows) == 1
        assert rows[0].reasoning == "Updated analysis."
        assert rows[0].edge == 0.10

    def test_returns_count(self, session):
        self._make_market(session, "cond-001")
        self._make_market(session, "cond-002")
        recs = [
            {
                "condition_id": "cond-001",
                "side": "YES",
                "ai_probability": 0.70,
                "market_price": 0.60,
                "edge": 0.098,
                "confidence": "HIGH",
                "reasoning": "Analysis 1.",
                "composite_score": None,
            },
            {
                "condition_id": "cond-002",
                "side": "NO",
                "ai_probability": 0.30,
                "market_price": 0.40,
                "edge": 0.098,
                "confidence": "MEDIUM",
                "reasoning": "Analysis 2.",
                "composite_score": None,
            },
        ]
        count = upsert_recommendations(session, recs)
        assert count == 2

    def test_optional_composite_score(self, session):
        self._make_market(session)
        recs = [
            {
                "condition_id": "cond-001",
                "side": "YES",
                "ai_probability": 0.70,
                "market_price": 0.60,
                "edge": 0.098,
                "confidence": "HIGH",
                "reasoning": "No composite score.",
                # composite_score intentionally omitted
            }
        ]
        count = upsert_recommendations(session, recs)
        assert count == 1


class TestExportCandidatesCLI:
    def test_export_outputs_json(self, engine):
        """export-candidates outputs valid JSON array to stdout."""
        # Seed data
        with Session(engine) as sess:
            market = MarketRow(
                condition_id="cli-001",
                question="CLI test?",
                description="CLI test desc.",
                category="tech",
                slug="cli-test",
                volume_24h=20_000.0,
                liquidity=10_000.0,
                end_date=_utcnow() + datetime.timedelta(days=4),
                active=True,
            )
            sess.add(market)
            sess.flush()
            snapshot = MarketSnapshotRow(
                condition_id="cli-001",
                yes_price=0.60,
                no_price=0.40,
                volume_24h=20_000.0,
                liquidity=10_000.0,
                scanned_at=_utcnow(),
            )
            sess.add(snapshot)
            sess.commit()

        from unittest.mock import patch

        runner = CliRunner()
        with patch("scout.cli.bridge.get_session") as mock_get_session:
            mock_get_session.return_value = Session(engine)
            result = runner.invoke(cli, ["export-candidates"])

        assert result.exit_code == 0, result.output
        data = json.loads(result.output)
        assert isinstance(data, list)
        assert len(data) == 1
        assert data[0]["condition_id"] == "cli-001"

    def test_export_limit_flag(self, engine):
        with Session(engine) as sess:
            for i in range(5):
                market = MarketRow(
                    condition_id=f"limit-{i:03d}",
                    question=f"Limit test {i}?",
                    description="desc",
                    category=None,
                    slug=None,
                    volume_24h=10_000.0,
                    liquidity=5_000.0,
                    end_date=_utcnow() + datetime.timedelta(days=2),
                    active=True,
                )
                sess.add(market)
            sess.flush()
            for i in range(5):
                snapshot = MarketSnapshotRow(
                    condition_id=f"limit-{i:03d}",
                    yes_price=0.50,
                    no_price=0.50,
                    volume_24h=10_000.0,
                    liquidity=5_000.0,
                    scanned_at=_utcnow(),
                )
                sess.add(snapshot)
            sess.commit()

        from unittest.mock import patch

        runner = CliRunner()
        with patch("scout.cli.bridge.get_session") as mock_get_session:
            mock_get_session.return_value = Session(engine)
            result = runner.invoke(cli, ["export-candidates", "--limit", "2"])

        assert result.exit_code == 0, result.output
        data = json.loads(result.output)
        assert len(data) <= 2


class TestImportRecommendationsCLI:
    def test_import_from_stdin(self, engine):
        """import-recommendations reads from stdin and upserts."""
        with Session(engine) as sess:
            market = MarketRow(
                condition_id="import-001",
                question="Import test?",
                description="desc",
                category=None,
                slug=None,
                volume_24h=10_000.0,
                liquidity=5_000.0,
                end_date=_utcnow() + datetime.timedelta(days=2),
                active=True,
            )
            sess.add(market)
            sess.commit()

        recs = json.dumps(
            [
                {
                    "condition_id": "import-001",
                    "side": "YES",
                    "ai_probability": 0.70,
                    "market_price": 0.60,
                    "edge": 0.098,
                    "confidence": "HIGH",
                    "reasoning": "Test import.",
                }
            ]
        )

        from unittest.mock import patch

        runner = CliRunner()
        with patch("scout.cli.bridge.get_session") as mock_get_session:
            mock_get_session.return_value = Session(engine)
            result = runner.invoke(cli, ["import-recommendations"], input=recs)

        assert result.exit_code == 0, result.output
        with Session(engine) as sess:
            rows = sess.query(RecommendationRow).all()
        assert len(rows) == 1

    def test_import_skips_low_confidence(self, engine):
        with Session(engine) as sess:
            market = MarketRow(
                condition_id="import-002",
                question="Import skip test?",
                description="desc",
                category=None,
                slug=None,
                volume_24h=10_000.0,
                liquidity=5_000.0,
                end_date=_utcnow() + datetime.timedelta(days=2),
                active=True,
            )
            sess.add(market)
            sess.commit()

        recs = json.dumps(
            [
                {
                    "condition_id": "import-002",
                    "side": "YES",
                    "ai_probability": 0.55,
                    "market_price": 0.50,
                    "edge": 0.048,
                    "confidence": "LOW",
                    "reasoning": "Weak.",
                }
            ]
        )

        from unittest.mock import patch

        runner = CliRunner()
        with patch("scout.cli.bridge.get_session") as mock_get_session:
            mock_get_session.return_value = Session(engine)
            result = runner.invoke(cli, ["import-recommendations"], input=recs)

        assert result.exit_code == 0, result.output
        with Session(engine) as sess:
            rows = sess.query(RecommendationRow).all()
        assert len(rows) == 0
