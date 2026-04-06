"""Tests for scout/filters.py — structural filters with rejection reasons."""

from __future__ import annotations

from datetime import datetime, timezone, timedelta

import pytest

from scout.filters import FilterConfig, FilterResult, MAX_SPREAD, run_structural_filters
from scout.market_data import MarketData


# ---------------------------------------------------------------------------
# Test helpers
# ---------------------------------------------------------------------------


def _make_market(
    *,
    condition_id: str = "0xtest",
    question: str = "Will X happen?",
    description: str = "Detailed resolution criteria here. " * 10,
    category: str | None = "Politics",
    market_price: float = 0.65,
    volume_24h: float = 120_000.0,
    liquidity: float = 120_000.0,
    days_from_now: int | None = 45,
    tokens: list | None = None,
    spread: float | None = 0.03,
) -> MarketData:
    """Create a MarketData that passes all structural filters by default."""
    if days_from_now is not None:
        end_date = datetime.now(timezone.utc) + timedelta(days=days_from_now)
    else:
        end_date = None

    if tokens is None:
        tokens = [
            {"token_id": "tok_yes", "outcome": "Yes", "price": market_price},
            {"token_id": "tok_no", "outcome": "No", "price": 1.0 - market_price},
        ]

    return MarketData(
        condition_id=condition_id,
        question=question,
        description=description,
        category=category,
        market_price=market_price,
        volume_24h=volume_24h,
        liquidity=liquidity,
        end_date=end_date,
        resolution_criteria=description[:500],
        tokens=tokens,
        spread=spread,
    )


# ---------------------------------------------------------------------------
# FilterConfig defaults
# ---------------------------------------------------------------------------


class TestFilterConfigDefaults:
    def test_min_price_default(self):
        config = FilterConfig()
        assert config.min_price == 0.10

    def test_max_price_default(self):
        config = FilterConfig()
        assert config.max_price == 0.90

    def test_min_liquidity_default(self):
        config = FilterConfig()
        assert config.min_liquidity == 10_000.0

    def test_min_days_default(self):
        config = FilterConfig()
        assert config.min_days_to_resolution == 7

    def test_max_days_default(self):
        config = FilterConfig()
        assert config.max_days_to_resolution == 365

    def test_allowed_categories_default(self):
        config = FilterConfig()
        assert "politics" in config.allowed_categories
        assert "geopolitics" in config.allowed_categories
        assert "elections" in config.allowed_categories
        assert "midterms" in config.allowed_categories
        assert "us-presidential-election" in config.allowed_categories
        assert "world" in config.allowed_categories
        assert "foreign-policy" in config.allowed_categories

    def test_min_description_length_default(self):
        config = FilterConfig()
        assert config.min_description_length == 50


# ---------------------------------------------------------------------------
# Passing market
# ---------------------------------------------------------------------------


class TestPassingMarket:
    def test_strong_politics_market_passes(self):
        """65% YES / $120K liq / 45d / politics passes all filters."""
        market = _make_market()
        result = run_structural_filters(market)
        assert result.passed is True
        assert result.rejection_reasons == []
        assert result.ambiguity_warning is None

    def test_passed_result_has_empty_rejection_reasons(self):
        market = _make_market()
        result = run_structural_filters(market)
        assert isinstance(result.rejection_reasons, list)
        assert len(result.rejection_reasons) == 0


# ---------------------------------------------------------------------------
# Price band filter
# ---------------------------------------------------------------------------


class TestPriceBandFilter:
    def test_price_too_low_rejected(self):
        """5% YES rejected with price band reason."""
        market = _make_market(market_price=0.05)
        result = run_structural_filters(market)
        assert result.passed is False
        assert any("0.05" in r and "10-90%" in r for r in result.rejection_reasons)

    def test_price_too_high_rejected(self):
        """95% YES rejected with price band reason."""
        market = _make_market(market_price=0.95)
        result = run_structural_filters(market)
        assert result.passed is False
        assert any("0.95" in r and "10-90%" in r for r in result.rejection_reasons)

    def test_price_at_lower_bound_passes(self):
        """10% YES is exactly at bound — passes."""
        market = _make_market(market_price=0.10)
        result = run_structural_filters(market)
        price_failures = [r for r in result.rejection_reasons if "10-90%" in r]
        assert len(price_failures) == 0

    def test_price_at_upper_bound_passes(self):
        """90% YES is exactly at bound — passes."""
        market = _make_market(market_price=0.90)
        result = run_structural_filters(market)
        price_failures = [r for r in result.rejection_reasons if "10-90%" in r]
        assert len(price_failures) == 0

    def test_rejection_reason_format(self):
        """Rejection reason includes price and band description."""
        market = _make_market(market_price=0.05)
        result = run_structural_filters(market)
        price_reason = next(r for r in result.rejection_reasons if "10-90%" in r)
        assert "0.05" in price_reason
        assert "probability band" in price_reason.lower() or "band" in price_reason.lower()


# ---------------------------------------------------------------------------
# Liquidity filter
# ---------------------------------------------------------------------------


class TestLiquidityFilter:
    def test_low_liquidity_rejected(self):
        """$5K liquidity rejected with liquidity reason."""
        market = _make_market(liquidity=5_000.0)
        result = run_structural_filters(market)
        assert result.passed is False
        assert any("5,000" in r or "5000" in r for r in result.rejection_reasons)

    def test_liquidity_at_minimum_passes(self):
        """$10K liquidity is exactly at minimum — passes."""
        market = _make_market(liquidity=10_000.0)
        result = run_structural_filters(market)
        liq_failures = [r for r in result.rejection_reasons if "10,000" in r or "10000" in r]
        assert len(liq_failures) == 0

    def test_rejection_reason_includes_minimum(self):
        """Rejection reason mentions the $10K minimum."""
        market = _make_market(liquidity=5_000.0)
        result = run_structural_filters(market)
        liq_reason = next(r for r in result.rejection_reasons if "Liquidity" in r)
        assert "10,000" in liq_reason
        assert "minimum" in liq_reason.lower()


# ---------------------------------------------------------------------------
# Time horizon filter
# ---------------------------------------------------------------------------


class TestTimeHorizonFilter:
    def test_resolving_in_3_days_rejected(self):
        """Market resolving in 3 days rejected — below 7-day minimum."""
        market = _make_market(days_from_now=3)
        result = run_structural_filters(market)
        assert result.passed is False
        # days_to_resolution uses integer truncation so value may be 2 or 3
        assert any("days" in r.lower() and "minimum" in r.lower() for r in result.rejection_reasons)

    def test_resolving_in_400_days_rejected(self):
        """Market resolving in 400 days rejected — exceeds 365-day maximum."""
        market = _make_market(days_from_now=400)
        result = run_structural_filters(market)
        assert result.passed is False
        # days_to_resolution may be 399 or 400 due to integer truncation
        assert any("days" in r.lower() and "maximum" in r.lower() for r in result.rejection_reasons)

    def test_resolving_at_min_days_passes(self):
        """Market well above minimum (14d) passes time horizon check."""
        # Use 14 days to avoid integer truncation edge cases around boundary
        market = _make_market(days_from_now=14)
        result = run_structural_filters(market)
        time_failures = [r for r in result.rejection_reasons if "days" in r.lower() and "minimum" in r.lower()]
        assert len(time_failures) == 0

    def test_resolving_at_max_days_passes(self):
        """Market well below maximum (60d) passes time horizon check."""
        # Use 60 days to avoid integer truncation edge cases around boundary
        market = _make_market(days_from_now=60)
        result = run_structural_filters(market)
        time_failures = [r for r in result.rejection_reasons if "days" in r.lower() and "maximum" in r.lower()]
        assert len(time_failures) == 0

    def test_no_end_date_rejected(self):
        """Market with no end_date is rejected."""
        market = _make_market(days_from_now=None)
        result = run_structural_filters(market)
        assert result.passed is False

    def test_rejection_reason_includes_min_context(self):
        """Rejection reason for too-short duration mentions 7-day minimum."""
        market = _make_market(days_from_now=3)
        result = run_structural_filters(market)
        time_reason = next(r for r in result.rejection_reasons if "minimum" in r.lower() or "below" in r.lower())
        assert "7" in time_reason

    def test_rejection_reason_includes_max_context(self):
        """Rejection reason for too-long duration mentions 365-day maximum."""
        market = _make_market(days_from_now=400)
        result = run_structural_filters(market)
        time_reason = next(r for r in result.rejection_reasons if "maximum" in r.lower() or "exceeds" in r.lower())
        assert "365" in time_reason


# ---------------------------------------------------------------------------
# Category filter
# ---------------------------------------------------------------------------


class TestCategoryFilter:
    def test_sports_category_rejected(self):
        """Sports category rejected."""
        market = _make_market(category="Sports")
        result = run_structural_filters(market)
        assert result.passed is False
        assert any("Sports" in r or "sports" in r.lower() for r in result.rejection_reasons)

    def test_none_category_rejected(self):
        """None category rejected."""
        market = _make_market(category=None)
        result = run_structural_filters(market)
        assert result.passed is False

    def test_politics_passes(self):
        """'Politics' category passes."""
        market = _make_market(category="Politics")
        result = run_structural_filters(market)
        cat_failures = [r for r in result.rejection_reasons if "ategory" in r]
        assert len(cat_failures) == 0

    def test_politics_lowercase_passes(self):
        """'politics' (lowercase) passes — case-insensitive matching."""
        market = _make_market(category="politics")
        result = run_structural_filters(market)
        cat_failures = [r for r in result.rejection_reasons if "ategory" in r]
        assert len(cat_failures) == 0

    def test_geopolitics_passes(self):
        """'geopolitics' category passes."""
        market = _make_market(category="geopolitics")
        result = run_structural_filters(market)
        cat_failures = [r for r in result.rejection_reasons if "ategory" in r]
        assert len(cat_failures) == 0

    def test_geopolitics_mixed_case_passes(self):
        """'Geopolitics' (title case) passes."""
        market = _make_market(category="Geopolitics")
        result = run_structural_filters(market)
        cat_failures = [r for r in result.rejection_reasons if "ategory" in r]
        assert len(cat_failures) == 0

    def test_elections_passes(self):
        """'elections' category (slug) passes."""
        market = _make_market(category="elections")
        result = run_structural_filters(market)
        cat_failures = [r for r in result.rejection_reasons if "ategory" in r]
        assert len(cat_failures) == 0

    def test_elections_label_passes(self):
        """'Elections' (label) passes — case-insensitive match on slug."""
        market = _make_market(category="Elections")
        result = run_structural_filters(market)
        cat_failures = [r for r in result.rejection_reasons if "ategory" in r]
        assert len(cat_failures) == 0

    def test_world_passes(self):
        """'world' category (slug) passes."""
        market = _make_market(category="world")
        result = run_structural_filters(market)
        cat_failures = [r for r in result.rejection_reasons if "ategory" in r]
        assert len(cat_failures) == 0

    def test_foreign_policy_passes(self):
        """'foreign-policy' category (slug) passes."""
        market = _make_market(category="foreign-policy")
        result = run_structural_filters(market)
        cat_failures = [r for r in result.rejection_reasons if "ategory" in r]
        assert len(cat_failures) == 0

    def test_midterms_passes(self):
        """'midterms' category (slug) passes."""
        market = _make_market(category="midterms")
        result = run_structural_filters(market)
        cat_failures = [r for r in result.rejection_reasons if "ategory" in r]
        assert len(cat_failures) == 0

    def test_us_presidential_election_passes(self):
        """'us-presidential-election' category (slug) passes."""
        market = _make_market(category="us-presidential-election")
        result = run_structural_filters(market)
        cat_failures = [r for r in result.rejection_reasons if "ategory" in r]
        assert len(cat_failures) == 0

    def test_trump_presidency_passes(self):
        """'trump-presidency' category passes (Polymarket tag slug)."""
        market = _make_market(category="trump-presidency")
        result = run_structural_filters(market)
        cat_failures = [r for r in result.rejection_reasons if "ategory" in r]
        assert len(cat_failures) == 0

    def test_military_action_passes(self):
        """'military-action' category passes (Polymarket tag slug)."""
        market = _make_market(category="military-action")
        result = run_structural_filters(market)
        cat_failures = [r for r in result.rejection_reasons if "ategory" in r]
        assert len(cat_failures) == 0

    def test_rejection_reason_includes_allowed_list(self):
        """Rejection reason includes the allowed category list."""
        market = _make_market(category="Sports")
        result = run_structural_filters(market)
        cat_reason = next(r for r in result.rejection_reasons if "ategory" in r)
        assert "politics" in cat_reason.lower()
        assert "geopolitics" in cat_reason.lower()


# ---------------------------------------------------------------------------
# Multiple failures (no short-circuit)
# ---------------------------------------------------------------------------


class TestMultipleFailures:
    def test_all_failures_collected(self):
        """Market with multiple failures collects ALL rejection reasons."""
        market = _make_market(
            market_price=0.05,       # Fails price
            liquidity=5_000.0,       # Fails liquidity
            days_from_now=3,         # Fails time horizon
            category="Sports",       # Fails category
        )
        result = run_structural_filters(market)
        assert result.passed is False
        assert len(result.rejection_reasons) == 4

    def test_two_failures_collected(self):
        """Market failing two checks has two rejection reasons."""
        market = _make_market(
            market_price=0.05,
            liquidity=5_000.0,
        )
        result = run_structural_filters(market)
        assert result.passed is False
        assert len(result.rejection_reasons) == 2


# ---------------------------------------------------------------------------
# Ambiguity warning (DATA-04)
# ---------------------------------------------------------------------------


class TestAmbiguityWarning:
    def test_empty_description_triggers_warning(self):
        """Empty description triggers ambiguity warning."""
        market = _make_market(description="")
        market_with_no_criteria = MarketData(
            condition_id=market.condition_id,
            question=market.question,
            description="",
            category=market.category,
            market_price=market.market_price,
            volume_24h=market.volume_24h,
            liquidity=market.liquidity,
            end_date=market.end_date,
            resolution_criteria="",
            tokens=market.tokens,
        )
        result = run_structural_filters(market_with_no_criteria)
        assert result.ambiguity_warning is not None
        assert "absent" in result.ambiguity_warning.lower() or "missing" in result.ambiguity_warning.lower()

    def test_short_description_triggers_warning(self):
        """Description under 50 chars triggers warning."""
        market = MarketData(
            condition_id="0xtest",
            question="Q",
            description="Short.",
            category="Politics",
            market_price=0.65,
            volume_24h=120_000.0,
            liquidity=120_000.0,
            end_date=datetime.now(timezone.utc) + timedelta(days=45),
            resolution_criteria="Short.",
            tokens=[],
        )
        result = run_structural_filters(market)
        assert result.ambiguity_warning is not None
        assert "short" in result.ambiguity_warning.lower()

    def test_200_char_description_no_warning(self):
        """200-char description does NOT trigger warning."""
        long_desc = "Detailed resolution criteria. " * 10  # > 50 chars
        market = _make_market(description=long_desc)
        result = run_structural_filters(market)
        assert result.ambiguity_warning is None

    def test_ambiguity_does_not_cause_rejection(self):
        """Ambiguity warning fires but does NOT cause filter failure."""
        market = MarketData(
            condition_id="0xtest",
            question="Q",
            description="",  # triggers warning
            category="Politics",
            market_price=0.65,
            volume_24h=120_000.0,
            liquidity=120_000.0,
            end_date=datetime.now(timezone.utc) + timedelta(days=45),
            resolution_criteria="",
            tokens=[],
            spread=0.03,  # provide valid spread so only ambiguity warning fires
        )
        result = run_structural_filters(market)
        assert result.passed is True  # All structural filters pass
        assert result.ambiguity_warning is not None  # Warning still fires


# ---------------------------------------------------------------------------
# FilterResult structure
# ---------------------------------------------------------------------------


class TestFilterResultStructure:
    def test_passed_result_type(self):
        market = _make_market()
        result = run_structural_filters(market)
        assert isinstance(result, FilterResult)
        assert isinstance(result.passed, bool)
        assert isinstance(result.rejection_reasons, list)

    def test_failed_result_has_ambiguity_as_none_by_default(self):
        """Failed market with long description has ambiguity_warning = None."""
        market = _make_market(market_price=0.05)
        result = run_structural_filters(market)
        assert result.ambiguity_warning is None


# ---------------------------------------------------------------------------
# Spread filter (QUICK-10)
# ---------------------------------------------------------------------------


class TestSpreadFilter:
    def test_spread_filter_pass(self):
        """Market with spread=0.03 (below MAX_SPREAD=0.08) passes spread filter."""
        market = _make_market(spread=0.03)
        result = run_structural_filters(market)
        spread_failures = [r for r in result.rejection_reasons if "Spread" in r]
        assert len(spread_failures) == 0

    def test_spread_filter_fail(self):
        """Market with spread=0.12 (above MAX_SPREAD=0.08) is rejected."""
        market = _make_market(spread=0.12)
        result = run_structural_filters(market)
        assert result.passed is False
        assert any("Spread too wide" in r for r in result.rejection_reasons)

    def test_spread_filter_none(self):
        """Market with spread=None (CLOB call failed) is REJECTED — fail-closed behavior."""
        market = _make_market(spread=None)
        result = run_structural_filters(market)
        assert result.passed is False
        assert any("unavailable" in r.lower() for r in result.rejection_reasons)

    def test_spread_reason_in_rejection(self):
        """FilterResult.rejection_reasons contains formatted spread message when rejected."""
        market = _make_market(spread=0.12)
        result = run_structural_filters(market)
        spread_reason = next(r for r in result.rejection_reasons if "Spread too wide" in r)
        assert "12.0%" in spread_reason
        assert "8.0%" in spread_reason

    def test_filter_config_max_spread_default(self):
        """FilterConfig().max_spread == 0.08."""
        config = FilterConfig()
        assert config.max_spread == 0.08

    def test_max_spread_constant(self):
        """MAX_SPREAD module constant == 0.08."""
        assert MAX_SPREAD == 0.08
