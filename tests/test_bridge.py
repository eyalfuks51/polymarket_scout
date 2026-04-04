"""Integration tests for CLI bridge commands (RED phase)."""

from __future__ import annotations

import asyncio
import datetime
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from click.testing import CliRunner
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from scout.cli.bridge import cli, deactivate_expired_markets, get_candidates_from_db, upsert_recommendations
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

    def test_expired_market_excluded(self, session):
        """An active market whose end_date is in the past must be excluded."""
        expired_market = MarketRow(
            condition_id="expired-001",
            question="Already resolved?",
            description="This market ended in the past.",
            category="politics",
            slug="already-resolved",
            volume_24h=20_000.0,
            liquidity=10_000.0,
            end_date=_utcnow().replace(tzinfo=None) - datetime.timedelta(days=4),
            active=True,
        )
        session.add(expired_market)
        session.flush()

        snapshot = MarketSnapshotRow(
            condition_id="expired-001",
            yes_price=0.50,
            no_price=0.50,
            volume_24h=20_000.0,
            liquidity=10_000.0,
            scanned_at=_utcnow().replace(tzinfo=None),
        )
        session.add(snapshot)
        session.commit()

        result = get_candidates_from_db(session)
        assert all(c["condition_id"] != "expired-001" for c in result)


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


# ---------------------------------------------------------------------------
# Phase 21 — base-rates CLI registration tests
# ---------------------------------------------------------------------------


class TestBaseRatesCLIRegistered:
    """Verify base_rates_cli is wired into the unified CLI group."""

    def test_base_rates_cli_registered(self):
        """'base-rates' appears as a subcommand of the cli group."""
        assert "base-rates" in cli.commands

    @patch("scout.base_rates.collect_resolved_markets", return_value=0)
    def test_base_rates_collect_invocable(self, mock_collect):
        """'scout base-rates collect' invokes without error (mocked collector)."""
        runner = CliRunner()
        result = runner.invoke(cli, ["base-rates", "collect"])
        assert result.exit_code == 0, result.output

    @patch("scout.base_rates.compute_base_rate_table", return_value=[])
    def test_base_rates_show_invocable(self, mock_table):
        """'scout base-rates show' invokes without error (mocked table)."""
        runner = CliRunner()
        result = runner.invoke(cli, ["base-rates", "show"])
        assert result.exit_code == 0, result.output


# ---------------------------------------------------------------------------
# Phase 21 — paper trade logging in _analyze_async
# ---------------------------------------------------------------------------


def _make_fake_report(recommendation: str = "BUY_YES") -> MagicMock:
    """Build a minimal mock AnalysisReport for _analyze_async tests."""
    report = MagicMock()

    # market_data
    report.market_data.question = "Will something happen by end of year?"
    report.market_data.market_price = 0.50
    report.market_data.liquidity = 100_000
    report.market_data.days_to_resolution = 30
    report.market_data.category = "Politics"
    report.market_data.condition_id = "0xtest"

    # filter_result
    report.filter_result.passed = True
    report.filter_result.rejection_reasons = []
    report.filter_result.ambiguity_warning = None

    # context
    report.context = None

    # fv_result
    report.fv_result.fair_value = 0.60
    report.fv_result.base_rate = 0.55
    report.fv_result.llm_adjustment = 0.05
    report.fv_result.edge = 0.10
    report.fv_result.edge_sufficient = True
    report.fv_result.confidence_note = "test"

    # debate_result
    report.debate_result.recommendation = recommendation
    report.debate_result.confidence = "HIGH"
    report.debate_result.calibrated_prob = 0.62
    report.debate_result.sizing_tier = "quarter_kelly"
    report.debate_result.bear_summary = "risk"
    report.debate_result.bull_summary = "upside"
    report.debate_result.total_cost_usd = 0.01

    # top-level cost
    report.total_cost_usd = 0.01

    return report


class TestAnalyzePaperTradeLogging:
    """Verify paper trade auto-logging in _analyze_async for BUY signals."""

    @patch("scout.paper_trader.log_buy_signal")
    @patch("scout.db.engine.get_session")
    @patch("scout.pipeline.analyze_market", new_callable=AsyncMock)
    def test_analyze_buy_signal_logs_paper_trade(
        self, mock_analyze, mock_get_session, mock_log_buy
    ):
        """BUY_YES triggers log_buy_signal call."""
        mock_analyze.return_value = _make_fake_report("BUY_YES")
        mock_session = MagicMock()
        mock_get_session.return_value = mock_session

        from scout.cli.bridge import _analyze_async

        asyncio.run(_analyze_async("https://polymarket.com/event/test", dry_run=False))

        mock_log_buy.assert_called_once()

    @patch("scout.paper_trader.log_buy_signal")
    @patch("scout.db.engine.get_session")
    @patch("scout.pipeline.analyze_market", new_callable=AsyncMock)
    def test_analyze_skip_signal_no_paper_trade(
        self, mock_analyze, mock_get_session, mock_log_buy
    ):
        """SKIP recommendation does NOT trigger log_buy_signal."""
        mock_analyze.return_value = _make_fake_report("SKIP")
        mock_session = MagicMock()
        mock_get_session.return_value = mock_session

        from scout.cli.bridge import _analyze_async

        asyncio.run(_analyze_async("https://polymarket.com/event/test", dry_run=False))

        mock_log_buy.assert_not_called()

    @patch("scout.paper_trader.log_buy_signal", side_effect=RuntimeError("DB error"))
    @patch("scout.db.engine.get_session")
    @patch("scout.pipeline.analyze_market", new_callable=AsyncMock)
    def test_analyze_paper_trade_failure_nonfatal(
        self, mock_analyze, mock_get_session, mock_log_buy
    ):
        """Paper trade logging failure does NOT crash _analyze_async."""
        mock_analyze.return_value = _make_fake_report("BUY_YES")
        mock_session = MagicMock()
        mock_get_session.return_value = mock_session

        from scout.cli.bridge import _analyze_async

        # Should complete without raising
        asyncio.run(_analyze_async("https://polymarket.com/event/test", dry_run=False))


# ---------------------------------------------------------------------------
# Task 2 — deactivate_expired_markets
# ---------------------------------------------------------------------------


class TestDeactivateExpiredMarkets:
    def test_deactivates_past_end_date(self, session):
        """An active market whose end_date is in the past should be deactivated."""
        market = MarketRow(
            condition_id="expired-deact-001",
            question="Already over?",
            description="Market ended yesterday.",
            category="politics",
            slug="already-over",
            volume_24h=10_000.0,
            liquidity=5_000.0,
            end_date=_utcnow().replace(tzinfo=None) - datetime.timedelta(days=1),
            active=True,
        )
        session.add(market)
        session.commit()

        count = deactivate_expired_markets(session)

        assert count == 1
        session.refresh(market)
        assert market.active is False

    def test_leaves_future_markets_active(self, session):
        """An active market whose end_date is in the future must remain active."""
        market = MarketRow(
            condition_id="future-001",
            question="Future event?",
            description="Market ends in a week.",
            category="sports",
            slug="future-event",
            volume_24h=8_000.0,
            liquidity=4_000.0,
            end_date=_utcnow().replace(tzinfo=None) + datetime.timedelta(days=7),
            active=True,
        )
        session.add(market)
        session.commit()

        count = deactivate_expired_markets(session)

        assert count == 0
        session.refresh(market)
        assert market.active is True
