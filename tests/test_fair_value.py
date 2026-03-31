"""TDD tests for fair value computation engine.

Tests cover all computation paths:
- FairValueResult dataclass structure
- Base rate lookup and fallback (CAL-05)
- LLM adjustment clamping (CAL-03)
- Fair value clamping to [0.05, 0.95]
- Edge calculation and threshold (CAL-04)
- Confidence note formatting (CAL-05)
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
    base_rate_return: tuple[float | None, int],
    llm_adjustment: float | None = None,
) -> FairValueResult:
    """Call compute_fair_value with a patched get_base_rate.

    Patches scout.fair_value.get_base_rate so no DB is needed in tests.
    """
    with patch("scout.fair_value.get_base_rate", return_value=base_rate_return):
        return compute_fair_value(market_price, llm_adjustment=llm_adjustment)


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
