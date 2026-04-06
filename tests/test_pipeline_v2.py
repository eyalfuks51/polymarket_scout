"""Tests for v2.0 pipeline orchestration (scout/pipeline.py).

All external calls are mocked — no real API calls are made.
Covers: analyze_market happy path, filter-fail short-circuit,
        scan_markets phase1_only mode, scan_markets top_n debate selection.
"""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from scout.debate import AgentUsage, BearCase, BullCase, DebateResult
from scout.context_engine import ContextReport
from scout.fair_value import FairValueResult
from scout.filters import FilterResult
from scout.market_data import MarketData
from scout.pipeline import AnalysisReport, analyze_market, scan_markets


# ---------------------------------------------------------------------------
# Fixtures — canonical test objects
# ---------------------------------------------------------------------------


def _make_market(
    condition_id: str = "0xabc",
    market_price: float = 0.55,
    liquidity: float = 100_000.0,
    category: str | None = "politics",
    days_offset: int = 30,
) -> MarketData:
    return MarketData(
        condition_id=condition_id,
        question=f"Will X happen? ({condition_id})",
        description="Full description text here for testing purposes.",
        category=category,
        market_price=market_price,
        volume_24h=50_000.0,
        liquidity=liquidity,
        end_date=datetime(2026, 5, 1, tzinfo=UTC),
        resolution_criteria="Resolves YES if X happens.",
        tokens=[{"token_id": "t1", "outcome": "YES", "price": market_price}],
    )


def _make_filter_result(passed: bool = True) -> FilterResult:
    return FilterResult(
        passed=passed,
        rejection_reasons=[] if passed else ["Price outside band"],
        ambiguity_warning=None,
    )


def _make_context_report(llm_adjustment: float = 0.05) -> ContextReport:
    return ContextReport(
        news_summary=["Recent news 1", "Recent news 2"],
        comparable_events=["Event A resolved YES in 2024"],
        resolution_nuances="Resolves if official statement is made.",
        structural_factors=["Short time horizon favors stability"],
        llm_adjustment=llm_adjustment,
        adjustment_reasoning="News leans positive.",
    )


def _make_fv_result(
    fair_value: float = 0.60,
    edge: float = 0.05,
    edge_sufficient: bool = True,
) -> FairValueResult:
    return FairValueResult(
        fair_value=fair_value,
        base_rate=0.55,
        llm_adjustment=0.05,
        edge=edge,
        edge_sufficient=edge_sufficient,
        confidence_note="Base rate from 20 markets.",
    )


def _make_bear() -> BearCase:
    return BearCase(
        risk_factors=["Risk 1", "Risk 2"],
        failure_argument="Bear argument here.",
        estimated_failure_prob=0.40,
        bear_summary="Bear one-liner.",
    )


def _make_bull() -> BullCase:
    return BullCase(
        success_factors=["Factor 1", "Factor 2"],
        success_argument="Bull argument here.",
        estimated_success_prob=0.65,
        bull_summary="Bull one-liner.",
    )


def _make_zero_usage() -> AgentUsage:
    return AgentUsage(input_tokens=0, output_tokens=0, cost_usd=0.0)


def _make_debate_result() -> DebateResult:
    return DebateResult(
        bear=_make_bear(),
        bull=_make_bull(),
        calibrated_prob=0.62,
        calibrator_adjustment=0.02,
        confidence="HIGH",
        recommendation="BUY_YES",
        sizing_tier="normal",
        edge=0.07,
        disagreement_score=0.25,
        extraordinary_flag=False,
        extraordinary_reasoning="",
        raw_adjustment=0.02,
        bear_summary="Bear one-liner.",
        bull_summary="Bull one-liner.",
        bear_usage=_make_zero_usage(),
        bull_usage=_make_zero_usage(),
        calibrator_usage=_make_zero_usage(),
        total_cost_usd=0.0,
    )


# ---------------------------------------------------------------------------
# Task 1a: analyze_market happy path
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_analyze_market_happy_path():
    """analyze_market returns full AnalysisReport when filters pass."""
    market = _make_market()
    ctx = _make_context_report()
    fv = _make_fv_result()
    debate = _make_debate_result()

    with (
        patch("scout.pipeline.fetch_market_data", new=AsyncMock(return_value=market)),
        patch("scout.pipeline.run_structural_filters", return_value=_make_filter_result(passed=True)),
        patch("scout.pipeline.generate_context_report", new=AsyncMock(return_value=ctx)),
        patch("scout.pipeline.compute_fair_value", return_value=fv),
        patch("scout.pipeline.run_debate", new=AsyncMock(return_value=debate)),
    ):
        report = await analyze_market("0xabc")

    assert isinstance(report, AnalysisReport)
    assert report.market_data is market
    assert report.filter_result.passed is True
    assert report.context is ctx
    assert report.fv_result is fv
    assert report.debate_result is debate
    assert report.total_cost_usd == debate.total_cost_usd


# ---------------------------------------------------------------------------
# Task 1b: analyze_market short-circuits on filter failure
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_analyze_market_filter_fail_returns_no_downstream():
    """analyze_market short-circuits when filters fail: no context, fv, or debate."""
    market = _make_market(market_price=0.05)  # price outside band

    with (
        patch("scout.pipeline.fetch_market_data", new=AsyncMock(return_value=market)),
        patch("scout.pipeline.run_structural_filters", return_value=_make_filter_result(passed=False)),
        patch("scout.pipeline.generate_context_report", new=AsyncMock()) as mock_ctx,
        patch("scout.pipeline.compute_fair_value") as mock_fv,
        patch("scout.pipeline.run_debate", new=AsyncMock()) as mock_debate,
    ):
        report = await analyze_market("0xabc")

    assert isinstance(report, AnalysisReport)
    assert report.filter_result.passed is False
    assert report.context is None
    assert report.fv_result is None
    assert report.debate_result is None
    assert report.total_cost_usd == 0.0
    # None of the downstream calls should have been made
    mock_ctx.assert_not_called()
    mock_fv.assert_not_called()
    mock_debate.assert_not_called()


# ---------------------------------------------------------------------------
# Task 1c: scan_markets phase1_only=True skips debate
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_scan_markets_phase1_only_no_debate():
    """scan_markets with phase1_only=True returns reports with debate_result=None."""
    market1 = _make_market(condition_id="0x001", market_price=0.55)
    market2 = _make_market(condition_id="0x002", market_price=0.45)

    gamma_market1 = MagicMock()
    gamma_market1.condition_id = "0x001"
    gamma_market1.category = "politics"
    gamma_market2 = MagicMock()
    gamma_market2.condition_id = "0x002"
    gamma_market2.category = "politics"

    mock_gamma = AsyncMock()
    mock_gamma.fetch_active_markets_via_events = AsyncMock(return_value=[gamma_market1, gamma_market2])
    mock_gamma.close = AsyncMock()

    ctx = _make_context_report()
    fv = _make_fv_result(edge=0.05, edge_sufficient=True)

    with (
        patch("scout.pipeline.GammaClient", return_value=mock_gamma),
        patch("scout.pipeline.fetch_market_data", new=AsyncMock(side_effect=[market1, market2])),
        patch("scout.pipeline.run_structural_filters", return_value=_make_filter_result(passed=True)),
        patch("scout.pipeline.generate_context_report", new=AsyncMock(return_value=ctx)),
        patch("scout.pipeline.compute_fair_value", return_value=fv),
        patch("scout.pipeline.run_debate", new=AsyncMock()) as mock_debate,
    ):
        reports = await scan_markets(phase1_only=True)

    assert len(reports) == 2
    for r in reports:
        assert r.debate_result is None
    mock_debate.assert_not_called()


# ---------------------------------------------------------------------------
# Task 1d: scan_markets selects top_n by edge for debate
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_scan_markets_debates_top_n_by_edge():
    """scan_markets runs debate only on top_n markets with edge_sufficient=True."""
    # 3 markets: only top 2 (by edge) should be debated
    markets = [
        _make_market(condition_id="0x001", market_price=0.55),
        _make_market(condition_id="0x002", market_price=0.40),
        _make_market(condition_id="0x003", market_price=0.50),
    ]
    fv_results = [
        _make_fv_result(fair_value=0.70, edge=0.15, edge_sufficient=True),   # 0x001 — big edge
        _make_fv_result(fair_value=0.55, edge=0.15, edge_sufficient=True),   # 0x002 — big edge
        _make_fv_result(fair_value=0.52, edge=0.02, edge_sufficient=False),  # 0x003 — small edge, skip
    ]

    gamma_markets = [MagicMock() for m in markets]
    for gm, m in zip(gamma_markets, markets):
        gm.condition_id = m.condition_id
        gm.category = "politics"

    mock_gamma = AsyncMock()
    mock_gamma.fetch_active_markets_via_events = AsyncMock(return_value=gamma_markets)
    mock_gamma.close = AsyncMock()

    ctx = _make_context_report()
    debate = _make_debate_result()

    with (
        patch("scout.pipeline.GammaClient", return_value=mock_gamma),
        patch("scout.pipeline.fetch_market_data", new=AsyncMock(side_effect=markets)),
        patch("scout.pipeline.run_structural_filters", return_value=_make_filter_result(passed=True)),
        patch("scout.pipeline.generate_context_report", new=AsyncMock(return_value=ctx)),
        patch("scout.pipeline.compute_fair_value", side_effect=fv_results),
        patch("scout.pipeline.run_debate", new=AsyncMock(return_value=debate)) as mock_debate,
    ):
        reports = await scan_markets(phase1_only=False, top_n=2)

    # Debate called exactly 2 times (top_n=2, edge_sufficient=True for first two)
    assert mock_debate.call_count == 2

    # Reports with debate have debate_result set; edge-insufficient gets None
    debated = [r for r in reports if r.debate_result is not None]
    non_debated = [r for r in reports if r.debate_result is None]
    assert len(debated) == 2
    assert len(non_debated) == 1
    assert non_debated[0].market_data.condition_id == "0x003"


# ---------------------------------------------------------------------------
# Task 1e: scan_markets skips markets that fail structural filters
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_scan_markets_filters_out_failing_markets():
    """scan_markets excludes markets that fail structural filters from phase1+ stages."""
    markets = [
        _make_market(condition_id="0x001"),  # will pass
        _make_market(condition_id="0x002"),  # will fail
    ]

    gamma_markets = [MagicMock() for _ in markets]
    for gm, m in zip(gamma_markets, markets):
        gm.condition_id = m.condition_id
        gm.category = "politics"

    mock_gamma = AsyncMock()
    mock_gamma.fetch_active_markets_via_events = AsyncMock(return_value=gamma_markets)
    mock_gamma.close = AsyncMock()

    filter_results = [
        _make_filter_result(passed=True),
        _make_filter_result(passed=False),
    ]
    ctx = _make_context_report()
    fv = _make_fv_result(edge_sufficient=False)

    with (
        patch("scout.pipeline.GammaClient", return_value=mock_gamma),
        patch("scout.pipeline.fetch_market_data", new=AsyncMock(side_effect=markets)),
        patch("scout.pipeline.run_structural_filters", side_effect=filter_results),
        patch("scout.pipeline.generate_context_report", new=AsyncMock(return_value=ctx)) as mock_ctx,
        patch("scout.pipeline.compute_fair_value", return_value=fv),
        patch("scout.pipeline.run_debate", new=AsyncMock()) as mock_debate,
    ):
        reports = await scan_markets(phase1_only=False)

    # Both markets appear in results (we still return them, just with None fields)
    assert len(reports) == 2

    # Context generated only for the passing market
    assert mock_ctx.call_count == 1

    # No debate because edge_sufficient=False
    mock_debate.assert_not_called()


# ---------------------------------------------------------------------------
# TestDomainProfileWiring — WIRE-03: domain_profile lookup and passthrough
# ---------------------------------------------------------------------------


class TestDomainProfileWiring:
    """Verify analyze_market resolves DomainProfile by market.category and
    passes it through to both generate_context_report and run_debate.
    """

    @pytest.mark.asyncio
    async def test_politics_market_resolves_politics_profile(self):
        """Politics category triggers politics DomainProfile injected into context."""
        market = _make_market(category="elections")
        ctx = _make_context_report()
        fv = _make_fv_result()
        debate = _make_debate_result()

        with (
            patch("scout.pipeline.fetch_market_data", new=AsyncMock(return_value=market)),
            patch("scout.pipeline.run_structural_filters", return_value=_make_filter_result(passed=True)),
            patch("scout.pipeline.generate_context_report", new=AsyncMock(return_value=ctx)) as mock_ctx,
            patch("scout.pipeline.compute_fair_value", return_value=fv),
            patch("scout.pipeline.run_debate", new=AsyncMock(return_value=debate)),
        ):
            await analyze_market("0xabc")

        _, kwargs = mock_ctx.call_args
        assert "domain_profile" in kwargs, "domain_profile kwarg must be passed to generate_context_report"
        assert kwargs["domain_profile"].name == "politics"

    @pytest.mark.asyncio
    async def test_unknown_category_resolves_default_profile(self):
        """Unknown category slug resolves to default DomainProfile (empty guidance)."""
        market = _make_market(category="sports")
        ctx = _make_context_report()
        fv = _make_fv_result()
        debate = _make_debate_result()

        with (
            patch("scout.pipeline.fetch_market_data", new=AsyncMock(return_value=market)),
            patch("scout.pipeline.run_structural_filters", return_value=_make_filter_result(passed=True)),
            patch("scout.pipeline.generate_context_report", new=AsyncMock(return_value=ctx)) as mock_ctx,
            patch("scout.pipeline.compute_fair_value", return_value=fv),
            patch("scout.pipeline.run_debate", new=AsyncMock(return_value=debate)),
        ):
            await analyze_market("0xabc")

        _, kwargs = mock_ctx.call_args
        assert "domain_profile" in kwargs, "domain_profile kwarg must be passed even for unknown category"
        assert kwargs["domain_profile"].name == "default"

    @pytest.mark.asyncio
    async def test_none_category_resolves_default_profile(self):
        """None category resolves to default DomainProfile (empty guidance)."""
        market = _make_market(category=None)
        ctx = _make_context_report()
        fv = _make_fv_result()
        debate = _make_debate_result()

        with (
            patch("scout.pipeline.fetch_market_data", new=AsyncMock(return_value=market)),
            patch("scout.pipeline.run_structural_filters", return_value=_make_filter_result(passed=True)),
            patch("scout.pipeline.generate_context_report", new=AsyncMock(return_value=ctx)) as mock_ctx,
            patch("scout.pipeline.compute_fair_value", return_value=fv),
            patch("scout.pipeline.run_debate", new=AsyncMock(return_value=debate)),
        ):
            await analyze_market("0xabc")

        _, kwargs = mock_ctx.call_args
        assert "domain_profile" in kwargs
        assert kwargs["domain_profile"].name == "default"

    @pytest.mark.asyncio
    async def test_domain_profile_passed_to_debate(self):
        """The same DomainProfile is forwarded to run_debate."""
        market = _make_market(category="elections")
        ctx = _make_context_report()
        fv = _make_fv_result()
        debate = _make_debate_result()

        with (
            patch("scout.pipeline.fetch_market_data", new=AsyncMock(return_value=market)),
            patch("scout.pipeline.run_structural_filters", return_value=_make_filter_result(passed=True)),
            patch("scout.pipeline.generate_context_report", new=AsyncMock(return_value=ctx)),
            patch("scout.pipeline.compute_fair_value", return_value=fv),
            patch("scout.pipeline.run_debate", new=AsyncMock(return_value=debate)) as mock_debate,
        ):
            await analyze_market("0xabc")

        _, kwargs = mock_debate.call_args
        assert "domain_profile" in kwargs, "domain_profile kwarg must be passed to run_debate"
        assert kwargs["domain_profile"].name == "politics"

    @pytest.mark.asyncio
    async def test_filter_fail_skips_context_and_debate(self):
        """Filter failure short-circuits pipeline — context and debate not called."""
        market = _make_market(category="elections")

        with (
            patch("scout.pipeline.fetch_market_data", new=AsyncMock(return_value=market)),
            patch("scout.pipeline.run_structural_filters", return_value=_make_filter_result(passed=False)),
            patch("scout.pipeline.generate_context_report", new=AsyncMock()) as mock_ctx,
            patch("scout.pipeline.run_debate", new=AsyncMock()) as mock_debate,
        ):
            report = await analyze_market("0xabc")

        assert report.context is None
        assert report.debate_result is None
        mock_ctx.assert_not_called()
        mock_debate.assert_not_called()


# ---------------------------------------------------------------------------
# TestCategoryCalibrationWiring — CALS-03: category threaded to compute_fair_value
# ---------------------------------------------------------------------------


class TestCategoryCalibrationWiring:
    """Verify analyze_market passes market.category to compute_fair_value (CALS-03)."""

    @pytest.mark.asyncio
    async def test_analyze_market_passes_category_to_fair_value(self):
        """analyze_market forwards market.category as category= kwarg to compute_fair_value."""
        market = _make_market(category="electoral-politics")
        ctx = _make_context_report()
        fv = _make_fv_result()
        debate = _make_debate_result()

        mock_fv = MagicMock(return_value=fv)

        with (
            patch("scout.pipeline.fetch_market_data", new=AsyncMock(return_value=market)),
            patch("scout.pipeline.run_structural_filters", return_value=_make_filter_result(passed=True)),
            patch("scout.pipeline.generate_context_report", new=AsyncMock(return_value=ctx)),
            patch("scout.pipeline.compute_fair_value", mock_fv),
            patch("scout.pipeline.run_debate", new=AsyncMock(return_value=debate)),
        ):
            await analyze_market("0xabc")

        mock_fv.assert_called_once()
        _, kwargs = mock_fv.call_args
        assert "category" in kwargs, "compute_fair_value must receive category kwarg"
        assert kwargs["category"] == "electoral-politics"
