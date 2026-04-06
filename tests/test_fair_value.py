"""TDD tests for fair value computation engine.

Tests cover all computation paths:
- FairValueResult dataclass structure
- Base rate lookup and fallback (CAL-05)
- LLM adjustment clamping (CAL-03)
- Fair value clamping to [0.05, 0.95]
- Edge calculation and threshold (CAL-04)
- Confidence note formatting (CAL-05)
- Horizon-aware base rate integration
"""

from __future__ import annotations

from unittest.mock import patch

import pytest

from scout.fair_value import (
    FairValueResult,  # noqa: E402
    compute_fair_value,
)

# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _compute(
    market_price: float,
    base_rate_return: tuple[float | None, int] | tuple[float | None, int, str],
    llm_adjustment: float | None = None,
    horizon: int | None = None,
) -> FairValueResult:
    """Call compute_fair_value with a patched get_base_rate.

    Patches scout.fair_value.get_base_rate so no DB is needed in tests.
    Accepts 2-tuple (old format) or 3-tuple (new format with source).
    """
    # Normalize to 3-tuple — default source to "bucket" for old-style tests
    if len(base_rate_return) == 2:
        normalized = (*base_rate_return, "bucket" if base_rate_return[0] is not None else "none")
    else:
        normalized = base_rate_return
    with patch("scout.fair_value.get_base_rate", return_value=normalized):
        return compute_fair_value(
            market_price, llm_adjustment=llm_adjustment, horizon=horizon
        )


# ---------------------------------------------------------------------------
# Test: FairValueResult dataclass fields
# ---------------------------------------------------------------------------

class TestFairValueResultDataclass:
    def test_has_all_required_fields(self):
        result = _compute(0.65, (0.62, 47))
        # Verify all six fields exist and are accessible
        assert hasattr(result, "fair_value")
        assert hasattr(result, "base_rate")
        assert hasattr(result, "llm_adjustment")
        assert hasattr(result, "edge")
        assert hasattr(result, "edge_sufficient")
        assert hasattr(result, "confidence_note")

    def test_field_types(self):
        result = _compute(0.65, (0.62, 47))
        assert isinstance(result.fair_value, float)
        assert isinstance(result.base_rate, float)
        assert isinstance(result.llm_adjustment, float)
        assert isinstance(result.edge, float)
        assert isinstance(result.edge_sufficient, bool)
        assert isinstance(result.confidence_note, str)


# ---------------------------------------------------------------------------
# Test: Base rate lookup and fallback (CAL-05)
# ---------------------------------------------------------------------------

class TestBaseRateLookup:
    def test_normal_base_rate_lookup(self):
        """market_price=0.65, base_rate from DB returns (0.62, 47)."""
        result = _compute(0.65, (0.62, 47))
        assert result.base_rate == pytest.approx(0.62)
        assert "47" in result.confidence_note
        assert "60-70%" in result.confidence_note

    def test_missing_base_rate_falls_back_to_market_price(self):
        """market_price=0.65, DB returns (None, 0) -> falls back to market_price."""
        result = _compute(0.65, (None, 0))
        assert result.base_rate == pytest.approx(0.65)
        # confidence_note should mention no historical data or warning
        note_lower = result.confidence_note.lower()
        has_warning = (
            "no historical data" in note_lower
            or "warning" in note_lower
            or "fallback" in note_lower
        )
        assert has_warning

    def test_market_price_outside_range_falls_back(self):
        """market_price=0.05 (outside 10-90%) -> DB returns (None, 0) -> fallback."""
        result = _compute(0.05, (None, 0))
        assert result.base_rate == pytest.approx(0.05)
        note_lower = result.confidence_note.lower()
        has_warning = (
            "no historical data" in note_lower
            or "warning" in note_lower
            or "fallback" in note_lower
        )
        assert has_warning


# ---------------------------------------------------------------------------
# Test: LLM adjustment clamping (CAL-03)
# ---------------------------------------------------------------------------

class TestLLMAdjustmentClamping:
    def test_adjustment_within_bounds_applied_directly(self):
        """base_rate=0.60, llm_adjustment=+0.05 -> fair_value=0.65."""
        result = _compute(0.60, (0.60, 20), llm_adjustment=0.05)
        assert result.fair_value == pytest.approx(0.65)
        assert result.llm_adjustment == pytest.approx(0.05)

    def test_positive_adjustment_clamped_at_plus_10pp(self):
        """base_rate=0.60, llm_adjustment=+0.15 -> clamped to +0.10 -> fair_value=0.70."""
        result = _compute(0.60, (0.60, 20), llm_adjustment=0.15)
        assert result.fair_value == pytest.approx(0.70)
        assert result.llm_adjustment == pytest.approx(0.10)

    def test_negative_adjustment_clamped_at_minus_10pp(self):
        """base_rate=0.60, llm_adjustment=-0.20 -> clamped to -0.10 -> fair_value=0.50."""
        result = _compute(0.60, (0.60, 20), llm_adjustment=-0.20)
        assert result.fair_value == pytest.approx(0.50)
        assert result.llm_adjustment == pytest.approx(-0.10)

    def test_none_adjustment_treated_as_zero(self):
        """llm_adjustment=None -> treated as 0.0, fair_value=base_rate."""
        result = _compute(0.60, (0.60, 20), llm_adjustment=None)
        assert result.fair_value == pytest.approx(0.60)
        assert result.llm_adjustment == pytest.approx(0.0)


# ---------------------------------------------------------------------------
# Test: Fair value clamping to [0.05, 0.95]
# ---------------------------------------------------------------------------

class TestFairValueClamping:
    def test_clamped_to_0_95_at_upper_bound(self):
        """base_rate=0.90, llm_adjustment=+0.10 -> raw=1.00 -> clamped to 0.95."""
        result = _compute(0.90, (0.90, 10), llm_adjustment=0.10)
        assert result.fair_value == pytest.approx(0.95)

    def test_clamped_to_0_05_at_lower_bound(self):
        """base_rate=0.10, llm_adjustment=-0.10 -> raw=0.00 -> clamped to 0.05."""
        result = _compute(0.10, (0.10, 10), llm_adjustment=-0.10)
        assert result.fair_value == pytest.approx(0.05)


# ---------------------------------------------------------------------------
# Test: Edge calculation and threshold (CAL-04)
# ---------------------------------------------------------------------------

class TestEdgeCalculation:
    def test_positive_edge_sufficient(self):
        """fair_value=0.70, market_price=0.65 -> edge=0.05, edge_sufficient=True."""
        result = _compute(0.65, (0.70, 30), llm_adjustment=0.0)
        assert result.edge == pytest.approx(0.05)
        assert result.edge_sufficient is True

    def test_positive_edge_insufficient(self):
        """fair_value=0.66, market_price=0.65 -> edge=0.01, edge_sufficient=False."""
        result = _compute(0.65, (0.66, 30), llm_adjustment=0.0)
        assert result.edge == pytest.approx(0.01)
        assert result.edge_sufficient is False

    def test_negative_edge_sufficient(self):
        """fair_value=0.62, market_price=0.65 -> edge=-0.03, edge_sufficient=True."""
        result = _compute(0.65, (0.62, 30), llm_adjustment=0.0)
        assert result.edge == pytest.approx(-0.03)
        assert result.edge_sufficient is True

    def test_negative_edge_insufficient(self):
        """fair_value=0.64, market_price=0.65 -> edge=-0.01, edge_sufficient=False."""
        result = _compute(0.65, (0.64, 30), llm_adjustment=0.0)
        assert result.edge == pytest.approx(-0.01)
        assert result.edge_sufficient is False


# ---------------------------------------------------------------------------
# Test: Confidence note formatting (CAL-05)
# ---------------------------------------------------------------------------

class TestConfidenceNoteFormatting:
    def test_note_with_large_sample(self):
        """sample_count=47, bucket 60-70% -> note includes count and bucket label."""
        result = _compute(0.65, (0.62, 47))
        assert "47" in result.confidence_note
        assert "60-70%" in result.confidence_note

    def test_note_with_small_sample(self):
        """sample_count=3, bucket 60-70% -> note includes '3 historical markets'."""
        result = _compute(0.65, (0.62, 3))
        assert "3" in result.confidence_note

    def test_note_with_zero_sample_warns(self):
        """sample_count=0 (fallback) -> note contains warning about no historical data."""
        result = _compute(0.65, (None, 0))
        note_lower = result.confidence_note.lower()
        has_warning = (
            "no historical data" in note_lower
            or "warning" in note_lower
            or "fallback" in note_lower
        )
        assert has_warning


# ---------------------------------------------------------------------------
# Test: Integration — full pipeline through compute_fair_value
# ---------------------------------------------------------------------------

class TestComputeFairValueIntegration:
    def test_returns_fair_value_result_instance(self):
        result = _compute(0.65, (0.62, 47))
        assert isinstance(result, FairValueResult)

    def test_edge_computed_from_fair_value_minus_market_price(self):
        """edge = fair_value - market_price (not base_rate - market_price)."""
        result = _compute(0.60, (0.60, 20), llm_adjustment=0.08)
        # fair_value = 0.60 + 0.08 = 0.68, market_price = 0.60
        assert result.fair_value == pytest.approx(0.68)
        assert result.edge == pytest.approx(0.08)
        assert result.edge_sufficient is True

    def test_adjustment_stored_as_clamped_value(self):
        """llm_adjustment field on result is the clamped value, not original."""
        result = _compute(0.60, (0.60, 20), llm_adjustment=0.20)
        # Over +0.10 limit -> clamped to 0.10
        assert result.llm_adjustment == pytest.approx(0.10)


# ---------------------------------------------------------------------------
# Test: Horizon-aware fair value integration
# ---------------------------------------------------------------------------

class TestComputeFairValueHorizon:
    def test_horizon_14_passes_to_get_base_rate(self):
        """compute_fair_value(horizon=14) passes horizon=14 to get_base_rate."""
        with patch("scout.fair_value.get_base_rate", return_value=(0.613, 47, "bucket")) as mock_get:
            compute_fair_value(0.65, horizon=14)
        mock_get.assert_called_once()
        call_kwargs = mock_get.call_args
        assert call_kwargs.kwargs.get("horizon") == 14

    def test_horizon_none_passes_none_to_get_base_rate(self):
        """compute_fair_value(horizon=None) passes horizon=None (backwards compat)."""
        with patch("scout.fair_value.get_base_rate", return_value=(0.62, 47, "bucket")) as mock_get:
            compute_fair_value(0.65, horizon=None)
        mock_get.assert_called_once()
        call_kwargs = mock_get.call_args
        assert call_kwargs.kwargs.get("horizon") is None

    def test_confidence_note_mentions_horizon_14(self):
        """confidence_note includes '14 days before resolution' when horizon=14."""
        result = _compute(0.65, (0.613, 47), horizon=14)
        assert "14 days before resolution" in result.confidence_note

    def test_confidence_note_mentions_horizon_30(self):
        """confidence_note includes '30 days before resolution' when horizon=30."""
        result = _compute(0.65, (0.55, 20), horizon=30)
        assert "30 days before resolution" in result.confidence_note

    def test_confidence_note_no_horizon_mention_when_none(self):
        """confidence_note does NOT mention horizon when horizon=None."""
        result = _compute(0.65, (0.62, 47), horizon=None)
        assert "days before resolution" not in result.confidence_note

    def test_confidence_note_with_fallback_mentions_horizon(self):
        """When fallback (no data), confidence_note still mentions horizon if specified."""
        result = _compute(0.65, (None, 0), horizon=14)
        assert "14 days before resolution" in result.confidence_note

    def test_confidence_note_fallback_no_horizon_when_none(self):
        """When fallback (no data) and horizon=None, no horizon mention in note."""
        result = _compute(0.65, (None, 0), horizon=None)
        assert "days before resolution" not in result.confidence_note

    def test_horizon_does_not_affect_fair_value_formula(self):
        """The horizon parameter only affects which base rate is looked up, not the formula."""
        # Same base rate, same llm_adjustment — should give same fair_value regardless of horizon
        result_none = _compute(0.65, (0.613, 47), horizon=None)
        result_14 = _compute(0.65, (0.613, 47), horizon=14)
        assert result_none.fair_value == pytest.approx(result_14.fair_value)
        assert result_none.base_rate == pytest.approx(result_14.base_rate)

    def test_full_pipeline_horizon_14(self):
        """Integration test: compute_fair_value with horizon=14 returns correct result."""
        result = _compute(0.65, (0.613, 47), llm_adjustment=0.02, horizon=14)
        assert result.base_rate == pytest.approx(0.613)
        assert result.fair_value == pytest.approx(0.633)
        assert "14 days before resolution" in result.confidence_note
        assert "47" in result.confidence_note
        assert "60-70%" in result.confidence_note


# ---------------------------------------------------------------------------
# Test: compute_fair_value category param (CALS-03)
# ---------------------------------------------------------------------------

class TestComputeFairValueCategory:
    def test_category_param_uses_category_rate(self):
        """compute_fair_value(category='electoral-politics') passes category to get_base_rate."""
        with patch("scout.fair_value.get_base_rate", return_value=(0.70, 25, "bucket")) as mock_get:
            result = compute_fair_value(0.65, category="electoral-politics")
        mock_get.assert_called_once()
        call_kwargs = mock_get.call_args
        assert call_kwargs.kwargs.get("category") == "electoral-politics"
        assert result.base_rate == pytest.approx(0.70)

    def test_global_fallback_source_produces_correct_note(self):
        """source='global_fallback' produces confidence_note containing 'global fallback' and sample count."""
        with patch("scout.fair_value.get_base_rate", return_value=(0.55, 12, "global_fallback")):
            result = compute_fair_value(0.65, category="electoral-politics")
        note_lower = result.confidence_note.lower()
        assert "global fallback" in note_lower
        assert "12" in result.confidence_note

    def test_category_none_unchanged(self):
        """compute_fair_value(category=None) calls get_base_rate with category=None (backwards compat)."""
        with patch("scout.fair_value.get_base_rate", return_value=(0.62, 47, "bucket")) as mock_get:
            compute_fair_value(0.65, category=None)
        call_kwargs = mock_get.call_args
        assert call_kwargs.kwargs.get("category") is None
