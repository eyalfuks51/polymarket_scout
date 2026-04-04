"""Integration tests for AnalysisPipeline and run_analysis.

All external dependencies (ClaudeRunner, WhaleTracker, DB) are mocked or
use in-memory SQLite so no real network calls or disk I/O are needed.
"""

from __future__ import annotations

import asyncio
import os
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from scout.analysis.claude_runner import ClaudeAnalysis
from scout.analysis.composite import CompositeScore
from scout.analysis.pipeline import AnalysisPipeline, run_analysis
from scout.analysis.whale import WhaleSignal
from scout.config import RulesConfig
from scout.db.engine import init_db
from scout.db.models import Base, MarketRow, MarketSnapshotRow, RecommendationRow

# ---------------------------------------------------------------------------
# In-memory SQLite fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def engine():
    """Create an in-memory SQLite engine with all tables."""
    eng = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(eng)
    return eng


@pytest.fixture()
def session(engine):
    """Yield a session bound to the in-memory engine."""
    factory = sessionmaker(bind=engine)
    sess = factory()
    yield sess
    sess.close()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_rules_config(**overrides) -> RulesConfig:
    """Create a RulesConfig with permissive defaults for testing."""
    defaults = dict(
        min_edge=0.05,
        min_liquidity=1_000.0,
        min_hours_to_expiry=10,
        max_price=0.95,
        min_price=0.05,
        max_open_positions=10,
        max_trade_size=100.0,
        min_trade_size=1.0,
        max_position_pct=0.25,
        min_volume_24h=1_000.0,
    )
    defaults.update(overrides)
    config = RulesConfig.__new__(RulesConfig)
    for k, v in defaults.items():
        object.__setattr__(config, k, v)
    return config


def _make_candidate(
    condition_id: str = "cond-001",
    question: str = "Will X happen?",
    yes_price: float = 0.45,
    liquidity: float = 10_000.0,
    hours_to_expiry: float = 72.0,
) -> dict:
    return {
        "condition_id": condition_id,
        "question": question,
        "description": "Some description.",
        "hours_to_expiry": hours_to_expiry,
        "yes_price": yes_price,
        "no_price": 1.0 - yes_price,
        "volume_24h": 20_000.0,
        "liquidity": liquidity,
    }


def _make_analysis(
    probability: int = 65,
    confidence: str = "MEDIUM",
    recommended_side: str = "YES",
) -> ClaudeAnalysis:
    return ClaudeAnalysis(
        probability=probability,
        confidence=confidence,
        reasoning="Test reasoning.",
        risks=["risk A"],
        recommended_side=recommended_side,
    )


def _make_whale_signal(aligned: bool = True, direction: str = "YES") -> WhaleSignal:
    return WhaleSignal(
        condition_id="cond-001",
        yes_whale_count=3,
        no_whale_count=1,
        aligned=aligned,
        direction=direction,
        total_volume_usd=50_000.0,
    )


# ---------------------------------------------------------------------------
# Tests: full pipeline happy path
# ---------------------------------------------------------------------------


class TestPipelineHappyPath:
    async def test_candidate_passes_through_full_pipeline(self, session) -> None:
        """A candidate with good edge and confidence should produce a recommendation."""
        config = _make_rules_config()
        pipeline = AnalysisPipeline(config=config, balance=1000.0, session=session)

        # Both tiers return MEDIUM confidence with ~65% probability
        analysis = _make_analysis(probability=65, confidence="MEDIUM")
        whale = _make_whale_signal()

        pipeline._claude_runner = MagicMock()
        pipeline._claude_runner.run_tier1 = AsyncMock(return_value=analysis)
        pipeline._claude_runner.run_tier2 = AsyncMock(return_value=analysis)
        pipeline._whale_tracker = MagicMock()
        pipeline._whale_tracker.get_signal = AsyncMock(return_value=whale)
        pipeline._whale_tracker.close = AsyncMock()

        candidates = [_make_candidate(yes_price=0.45)]
        recommendations, all_analyzed = await pipeline.run(candidates)

        assert len(recommendations) == 1
        rec = recommendations[0]
        assert rec["condition_id"] == "cond-001"
        assert rec["side"] == "YES"
        assert "ai_probability" in rec
        assert "edge" in rec
        assert "composite_score" in rec
        assert "position_size_usd" in rec
        assert rec["position_size_usd"] > 0

    async def test_recommendation_has_all_required_fields(self, session) -> None:
        """Final recommendation must have all fields needed by import-recommendations."""
        config = _make_rules_config()
        pipeline = AnalysisPipeline(config=config, balance=1000.0, session=session)

        analysis = _make_analysis(probability=70, confidence="HIGH")
        whale = _make_whale_signal()

        pipeline._claude_runner = MagicMock()
        pipeline._claude_runner.run_tier1 = AsyncMock(return_value=analysis)
        pipeline._claude_runner.run_tier2 = AsyncMock(return_value=analysis)
        pipeline._whale_tracker = MagicMock()
        pipeline._whale_tracker.get_signal = AsyncMock(return_value=whale)
        pipeline._whale_tracker.close = AsyncMock()

        recs, _ = await pipeline.run([_make_candidate(yes_price=0.40)])
        assert len(recs) == 1

        required_fields = {
            "condition_id",
            "side",
            "ai_probability",
            "market_price",
            "edge",
            "confidence",
            "reasoning",
            "composite_score",
            "position_size_usd",
        }
        assert required_fields.issubset(set(recs[0].keys()))


# ---------------------------------------------------------------------------
# Tests: Tier 1 filtering
# ---------------------------------------------------------------------------


class TestTier1Filtering:
    async def test_low_confidence_tier1_is_skipped(self, session) -> None:
        """Tier 1 LOW confidence prevents Tier 2 invocation entirely."""
        config = _make_rules_config()
        pipeline = AnalysisPipeline(config=config, balance=1000.0, session=session)

        low_analysis = _make_analysis(confidence="LOW")

        tier1_mock = AsyncMock(return_value=low_analysis)
        tier2_mock = AsyncMock()

        pipeline._claude_runner = MagicMock()
        pipeline._claude_runner.run_tier1 = tier1_mock
        pipeline._claude_runner.run_tier2 = tier2_mock
        pipeline._whale_tracker = MagicMock()
        pipeline._whale_tracker.get_signal = AsyncMock(return_value=_make_whale_signal())
        pipeline._whale_tracker.close = AsyncMock()

        recs, _ = await pipeline.run([_make_candidate()])

        assert len(recs) == 0
        tier2_mock.assert_not_called()

    async def test_no_edge_tier1_is_skipped(self, session) -> None:
        """Tier 1 with insufficient edge is filtered before Tier 2."""
        config = _make_rules_config(min_edge=0.20)
        pipeline = AnalysisPipeline(config=config, balance=1000.0, session=session)

        # probability=50 at yes_price=0.49 => edge = 0.50-0.49-0.002 = 0.008 < 0.20
        low_edge_analysis = _make_analysis(probability=50, confidence="MEDIUM")

        tier2_mock = AsyncMock()
        pipeline._claude_runner = MagicMock()
        pipeline._claude_runner.run_tier1 = AsyncMock(return_value=low_edge_analysis)
        pipeline._claude_runner.run_tier2 = tier2_mock
        pipeline._whale_tracker = MagicMock()
        pipeline._whale_tracker.get_signal = AsyncMock(return_value=_make_whale_signal())
        pipeline._whale_tracker.close = AsyncMock()

        recs, _ = await pipeline.run([_make_candidate(yes_price=0.49)])

        assert len(recs) == 0
        tier2_mock.assert_not_called()

    async def test_tier1_none_result_is_skipped(self, session) -> None:
        """Tier 1 returning None (error) skips the candidate."""
        config = _make_rules_config()
        pipeline = AnalysisPipeline(config=config, balance=1000.0, session=session)

        pipeline._claude_runner = MagicMock()
        pipeline._claude_runner.run_tier1 = AsyncMock(return_value=None)
        pipeline._claude_runner.run_tier2 = AsyncMock()
        pipeline._whale_tracker = MagicMock()
        pipeline._whale_tracker.close = AsyncMock()

        recs, _ = await pipeline.run([_make_candidate()])
        assert len(recs) == 0


# ---------------------------------------------------------------------------
# Tests: Tier 2 filtering
# ---------------------------------------------------------------------------


class TestTier2Filtering:
    async def test_low_confidence_tier2_removes_candidate(self, session) -> None:
        """Tier 2 LOW confidence removes candidate even after Tier 1 pass."""
        config = _make_rules_config()
        pipeline = AnalysisPipeline(config=config, balance=1000.0, session=session)

        tier1_ok = _make_analysis(probability=65, confidence="MEDIUM")
        tier2_low = _make_analysis(probability=60, confidence="LOW")

        pipeline._claude_runner = MagicMock()
        pipeline._claude_runner.run_tier1 = AsyncMock(return_value=tier1_ok)
        pipeline._claude_runner.run_tier2 = AsyncMock(return_value=tier2_low)
        pipeline._whale_tracker = MagicMock()
        pipeline._whale_tracker.get_signal = AsyncMock(return_value=_make_whale_signal())
        pipeline._whale_tracker.close = AsyncMock()

        recs, _ = await pipeline.run([_make_candidate(yes_price=0.45)])
        assert len(recs) == 0

    async def test_max_tier2_limit_is_respected(self, session) -> None:
        """No more than max_tier2_per_run Tier 2 invocations happen per run."""
        config = _make_rules_config()
        pipeline = AnalysisPipeline(config=config, balance=1000.0, session=session)
        pipeline._max_tier2_per_run = 2  # Override to 2 for this test

        good_analysis = _make_analysis(probability=65, confidence="MEDIUM")
        whale = _make_whale_signal()

        tier2_mock = AsyncMock(return_value=good_analysis)
        pipeline._claude_runner = MagicMock()
        pipeline._claude_runner.run_tier1 = AsyncMock(return_value=good_analysis)
        pipeline._claude_runner.run_tier2 = tier2_mock
        pipeline._whale_tracker = MagicMock()
        pipeline._whale_tracker.get_signal = AsyncMock(return_value=whale)
        pipeline._whale_tracker.close = AsyncMock()

        # 5 candidates all passing Tier 1
        candidates = [
            _make_candidate(condition_id=f"cond-{i:03d}", yes_price=0.40)
            for i in range(5)
        ]
        await pipeline.run(candidates)

        # Tier 2 should have been called at most 2 times
        assert tier2_mock.call_count <= 2


# ---------------------------------------------------------------------------
# Tests: run_analysis imports from bridge
# ---------------------------------------------------------------------------


class TestRunAnalysisUsesbridge:
    def test_pipeline_imports_bridge_helpers(self) -> None:
        """run_analysis must import get_candidates_from_db and upsert_recommendations
        from scout.cli.bridge, not reimplement DB logic."""
        import inspect
        import scout.analysis.pipeline as pipeline_module

        source = inspect.getsource(pipeline_module)
        assert "from scout.cli.bridge import get_candidates_from_db, upsert_recommendations" in source

    async def test_run_analysis_calls_bridge_helpers(self) -> None:
        """run_analysis calls get_candidates_from_db and upsert_recommendations."""
        mock_analysis = _make_analysis(probability=65, confidence="MEDIUM")
        candidates = [_make_candidate(yes_price=0.40)]

        with (
            patch("scout.analysis.pipeline.get_session") as mock_session_factory,
            patch(
                "scout.analysis.pipeline.get_candidates_from_db",
                return_value=candidates,
            ) as mock_get_candidates,
            patch(
                "scout.analysis.pipeline.upsert_recommendations",
                return_value=1,
            ) as mock_upsert,
        ):
            # Provide a real mock session
            mock_session = MagicMock()
            mock_session_factory.return_value = mock_session

            # Patch AnalysisPipeline.run to return a fake recommendation
            fake_rec = {
                "condition_id": "cond-001",
                "side": "YES",
                "ai_probability": 65,
                "market_price": 0.40,
                "edge": 0.148,
                "confidence": "MEDIUM",
                "reasoning": "Test",
                "composite_score": 0.7,
                "position_size_usd": 10.0,
            }
            with patch.object(AnalysisPipeline, "run", AsyncMock(return_value=([fake_rec], []))):
                with patch.object(AnalysisPipeline, "close", AsyncMock()):
                    result, _, _usage = await run_analysis()

        mock_get_candidates.assert_called_once()
        mock_upsert.assert_called_once()
        assert result == [fake_rec]


# ---------------------------------------------------------------------------
# Tests: empty candidates
# ---------------------------------------------------------------------------


class TestEmptyCandidates:
    async def test_empty_candidates_returns_empty(self, session) -> None:
        config = _make_rules_config()
        pipeline = AnalysisPipeline(config=config, balance=1000.0, session=session)

        pipeline._claude_runner = MagicMock()
        pipeline._claude_runner.run_tier1 = AsyncMock()
        pipeline._claude_runner.run_tier2 = AsyncMock()
        pipeline._whale_tracker = MagicMock()
        pipeline._whale_tracker.close = AsyncMock()

        recs, analyzed = await pipeline.run([])
        assert recs == []
        assert analyzed == []
        pipeline._claude_runner.run_tier1.assert_not_called()


# ---------------------------------------------------------------------------
# Tests: parallel Tier 1 execution
# ---------------------------------------------------------------------------


class TestParallelTier1:
    """Tests for asyncio.Semaphore-gated concurrent Tier 1 analysis."""

    async def test_parallel_tier1_respects_concurrency_limit(self, session) -> None:
        """With max_parallel=2 and 5 candidates, never exceeds 2 concurrent."""
        config = _make_rules_config()
        pipeline = AnalysisPipeline(config=config, balance=1000.0, session=session)
        pipeline._max_parallel = 2

        max_concurrent = 0
        current = 0
        lock = asyncio.Lock()

        async def _mock_tier1(market: dict) -> ClaudeAnalysis:
            nonlocal max_concurrent, current
            async with lock:
                current += 1
                if current > max_concurrent:
                    max_concurrent = current
            await asyncio.sleep(0.01)
            async with lock:
                current -= 1
            return _make_analysis(probability=65, confidence="MEDIUM")

        pipeline._claude_runner = MagicMock()
        pipeline._claude_runner.run_tier1 = _mock_tier1
        pipeline._claude_runner.run_tier2 = AsyncMock(return_value=_make_analysis())
        pipeline._whale_tracker = MagicMock()
        pipeline._whale_tracker.get_signal = AsyncMock(return_value=_make_whale_signal())
        pipeline._whale_tracker.close = AsyncMock()

        candidates = [
            _make_candidate(condition_id=f"cond-{i:03d}", yes_price=0.40)
            for i in range(5)
        ]
        recs, all_analyzed = await pipeline.run(candidates)

        assert max_concurrent <= 2, f"Concurrency exceeded limit: {max_concurrent}"
        assert len(all_analyzed) == 5

    async def test_parallel_tier1_sequential_mode(self, session) -> None:
        """With max_parallel=1, concurrency never exceeds 1 (sequential)."""
        config = _make_rules_config()
        pipeline = AnalysisPipeline(config=config, balance=1000.0, session=session)
        pipeline._max_parallel = 1

        max_concurrent = 0
        current = 0
        lock = asyncio.Lock()

        async def _mock_tier1(market: dict) -> ClaudeAnalysis:
            nonlocal max_concurrent, current
            async with lock:
                current += 1
                if current > max_concurrent:
                    max_concurrent = current
            await asyncio.sleep(0.01)
            async with lock:
                current -= 1
            return _make_analysis(probability=65, confidence="MEDIUM")

        pipeline._claude_runner = MagicMock()
        pipeline._claude_runner.run_tier1 = _mock_tier1
        pipeline._claude_runner.run_tier2 = AsyncMock(return_value=_make_analysis())
        pipeline._whale_tracker = MagicMock()
        pipeline._whale_tracker.get_signal = AsyncMock(return_value=_make_whale_signal())
        pipeline._whale_tracker.close = AsyncMock()

        candidates = [
            _make_candidate(condition_id=f"cond-{i:03d}", yes_price=0.40)
            for i in range(3)
        ]
        recs, all_analyzed = await pipeline.run(candidates)

        assert max_concurrent == 1, f"Sequential mode violated: max_concurrent={max_concurrent}"

    async def test_parallel_tier1_results_correctness(self, session) -> None:
        """Parallel Tier 1 produces correct filtering: LOW confidence and insufficient edge are filtered."""
        config = _make_rules_config(min_edge=0.05)
        pipeline = AnalysisPipeline(config=config, balance=1000.0, session=session)
        pipeline._max_parallel = 3

        # Candidate 0: prob=65, MEDIUM, yes_price=0.40 → edge ~0.248 → passes
        # Candidate 1: prob=50, LOW, yes_price=0.45 → filtered by confidence
        # Candidate 2: prob=70, HIGH, yes_price=0.40 → edge ~0.298 → passes
        call_count = 0

        async def _mock_tier1(market: dict) -> ClaudeAnalysis:
            nonlocal call_count
            cid = market["condition_id"]
            if cid == "cond-000":
                return _make_analysis(probability=65, confidence="MEDIUM")
            elif cid == "cond-001":
                return _make_analysis(probability=50, confidence="LOW")
            else:
                return _make_analysis(probability=70, confidence="HIGH")

        tier2_mock = AsyncMock(return_value=_make_analysis(probability=65, confidence="MEDIUM"))
        pipeline._claude_runner = MagicMock()
        pipeline._claude_runner.run_tier1 = _mock_tier1
        pipeline._claude_runner.run_tier2 = tier2_mock
        pipeline._whale_tracker = MagicMock()
        pipeline._whale_tracker.get_signal = AsyncMock(return_value=_make_whale_signal())
        pipeline._whale_tracker.close = AsyncMock()

        candidates = [
            _make_candidate(condition_id="cond-000", yes_price=0.40),
            _make_candidate(condition_id="cond-001", yes_price=0.45),
            _make_candidate(condition_id="cond-002", yes_price=0.40),
        ]
        recs, all_analyzed = await pipeline.run(candidates)

        # All 3 got Tier 1 results (none returned None) → 3 in all_analyzed
        assert len(all_analyzed) == 3
        # Only cond-000 and cond-002 pass confidence+edge filter → 2 passed to Tier 2
        assert tier2_mock.call_count == 2

    async def test_parallel_tier1_fault_isolation(self, session) -> None:
        """If one Tier 1 call returns None, other candidates still complete."""
        config = _make_rules_config()
        pipeline = AnalysisPipeline(config=config, balance=1000.0, session=session)
        pipeline._max_parallel = 3

        async def _mock_tier1(market: dict) -> ClaudeAnalysis | None:
            if market["condition_id"] == "cond-001":
                return None  # Simulate failure
            return _make_analysis(probability=65, confidence="MEDIUM")

        pipeline._claude_runner = MagicMock()
        pipeline._claude_runner.run_tier1 = _mock_tier1
        pipeline._claude_runner.run_tier2 = AsyncMock(return_value=_make_analysis())
        pipeline._whale_tracker = MagicMock()
        pipeline._whale_tracker.get_signal = AsyncMock(return_value=_make_whale_signal())
        pipeline._whale_tracker.close = AsyncMock()

        candidates = [
            _make_candidate(condition_id="cond-000", yes_price=0.40),
            _make_candidate(condition_id="cond-001", yes_price=0.40),
            _make_candidate(condition_id="cond-002", yes_price=0.40),
        ]
        recs, all_analyzed = await pipeline.run(candidates)

        # Only 2 of 3 got non-None results
        assert len(all_analyzed) == 2
        analyzed_ids = {a["condition_id"] for a in all_analyzed}
        assert "cond-001" not in analyzed_ids

    async def test_max_parallel_env_var_default(self) -> None:
        """SCOUT_MAX_PARALLEL defaults to 3 when env var not set."""
        with patch.dict(os.environ, {}, clear=False):
            # Ensure it's not set
            os.environ.pop("SCOUT_MAX_PARALLEL", None)
            config = _make_rules_config()
            pipeline = AnalysisPipeline(config=config, balance=1000.0)
            assert pipeline._max_parallel == 3

    async def test_max_parallel_env_var_override(self) -> None:
        """SCOUT_MAX_PARALLEL env var overrides the default."""
        with patch.dict(os.environ, {"SCOUT_MAX_PARALLEL": "5"}):
            config = _make_rules_config()
            pipeline = AnalysisPipeline(config=config, balance=1000.0)
            assert pipeline._max_parallel == 5


# ---------------------------------------------------------------------------
# Tests: Kelly feasibility pre-check
# ---------------------------------------------------------------------------


class TestKellyFeasibility:
    def test_feasible_when_edge_large(self):
        from scout.analysis.rules import RulesConfig, RulesEngine

        config = RulesConfig()
        engine = RulesEngine(config=config, balance=155.0)
        assert engine.kelly_feasible(ai_probability_pct=65, market_price=0.40) is True

    def test_infeasible_when_edge_tiny(self):
        from scout.analysis.rules import RulesConfig, RulesEngine

        config = RulesConfig()
        engine = RulesEngine(config=config, balance=155.0)
        # prob=22%, price=0.135 -> Kelly = 0.25 * (0.22-0.135)/(1-0.135) * 155 = ~$3.80 < $5 min
        assert engine.kelly_feasible(ai_probability_pct=22, market_price=0.135) is False

    def test_infeasible_when_no_edge(self):
        from scout.analysis.rules import RulesConfig, RulesEngine

        config = RulesConfig()
        engine = RulesEngine(config=config, balance=155.0)
        assert engine.kelly_feasible(ai_probability_pct=30, market_price=0.40) is False


class TestKellyPreCheckSkipsTier2:
    async def test_tier2_not_called_when_kelly_infeasible(self, session) -> None:
        """run_tier2 is NOT called when Tier 1 prob + price yields zero Kelly size."""
        # Use a tiny balance so Kelly sizing is always below min_trade_size
        config = _make_rules_config(min_trade_size=5.0)
        pipeline = AnalysisPipeline(config=config, balance=10.0, session=session)

        # prob=22% at price=0.135 with $10 balance:
        # Kelly = 0.25 * (0.22-0.135)/(1-0.135) * 10 = ~$0.25 < $5 min_trade_size
        tier1_analysis = _make_analysis(probability=22, confidence="MEDIUM")
        tier2_mock = AsyncMock()

        pipeline._claude_runner = MagicMock()
        pipeline._claude_runner.run_tier1 = AsyncMock(return_value=tier1_analysis)
        pipeline._claude_runner.run_tier2 = tier2_mock
        pipeline._whale_tracker = MagicMock()
        pipeline._whale_tracker.get_signal = AsyncMock(return_value=_make_whale_signal())
        pipeline._whale_tracker.close = AsyncMock()

        candidates = [_make_candidate(yes_price=0.135)]
        recs, _ = await pipeline.run(candidates)

        assert len(recs) == 0
        tier2_mock.assert_not_called()
