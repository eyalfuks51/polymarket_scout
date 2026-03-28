"""Unit tests for composite score calculation."""

from __future__ import annotations

import pytest

from scout.analysis.composite import (
    CONFIDENCE_MAP,
    DEFAULT_WEIGHTS,
    CompositeScore,
    compute_composite_score,
)
from scout.analysis.whale import WhaleSignal


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _make_signal(
    aligned: bool,
    direction: str | None,
    condition_id: str = "cond-1",
) -> WhaleSignal:
    return WhaleSignal(
        condition_id=condition_id,
        yes_whale_count=2 if direction == "YES" else 0,
        no_whale_count=2 if direction == "NO" else 0,
        aligned=aligned,
        direction=direction,
        total_volume_usd=30_000.0,
    )


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

class TestConstants:
    def test_default_weights_keys(self):
        assert set(DEFAULT_WEIGHTS.keys()) == {"edge", "confidence", "whale"}

    def test_default_weights_values(self):
        assert DEFAULT_WEIGHTS["edge"] == pytest.approx(0.5)
        assert DEFAULT_WEIGHTS["confidence"] == pytest.approx(0.3)
        assert DEFAULT_WEIGHTS["whale"] == pytest.approx(0.2)

    def test_confidence_map(self):
        assert CONFIDENCE_MAP["HIGH"] == pytest.approx(1.0)
        assert CONFIDENCE_MAP["MEDIUM"] == pytest.approx(0.6)
        assert CONFIDENCE_MAP["LOW"] == pytest.approx(0.0)


# ---------------------------------------------------------------------------
# CompositeScore dataclass
# ---------------------------------------------------------------------------

class TestCompositeScore:
    def test_fields_exist(self):
        cs = CompositeScore(
            edge_component=0.8,
            confidence_component=0.6,
            whale_component=1.0,
            total=0.82,
        )
        assert cs.edge_component == pytest.approx(0.8)
        assert cs.confidence_component == pytest.approx(0.6)
        assert cs.whale_component == pytest.approx(1.0)
        assert cs.total == pytest.approx(0.82)


# ---------------------------------------------------------------------------
# Edge normalization
# ---------------------------------------------------------------------------

class TestEdgeNormalization:
    def test_edge_20pct_gives_full_component(self):
        cs = compute_composite_score(edge=0.20, confidence="HIGH")
        assert cs.edge_component == pytest.approx(1.0)

    def test_edge_above_20pct_capped_at_1(self):
        cs = compute_composite_score(edge=0.40, confidence="HIGH")
        assert cs.edge_component == pytest.approx(1.0)

    def test_edge_10pct_gives_half_component(self):
        cs = compute_composite_score(edge=0.10, confidence="HIGH")
        assert cs.edge_component == pytest.approx(0.5)

    def test_edge_0_gives_zero_component(self):
        cs = compute_composite_score(edge=0.0, confidence="HIGH")
        assert cs.edge_component == pytest.approx(0.0)

    def test_edge_5pct(self):
        cs = compute_composite_score(edge=0.05, confidence="HIGH")
        assert cs.edge_component == pytest.approx(0.25)


# ---------------------------------------------------------------------------
# Confidence mapping
# ---------------------------------------------------------------------------

class TestConfidenceMapping:
    def test_high_confidence(self):
        cs = compute_composite_score(edge=0.20, confidence="HIGH")
        assert cs.confidence_component == pytest.approx(1.0)

    def test_medium_confidence(self):
        cs = compute_composite_score(edge=0.20, confidence="MEDIUM")
        assert cs.confidence_component == pytest.approx(0.6)

    def test_low_confidence(self):
        cs = compute_composite_score(edge=0.20, confidence="LOW")
        assert cs.confidence_component == pytest.approx(0.0)


# ---------------------------------------------------------------------------
# Whale component
# ---------------------------------------------------------------------------

class TestWhaleComponent:
    def test_no_signal_gives_zero(self):
        cs = compute_composite_score(edge=0.20, confidence="HIGH", whale_signal=None)
        assert cs.whale_component == pytest.approx(0.0)

    def test_not_aligned_gives_zero(self):
        signal = _make_signal(aligned=False, direction=None)
        cs = compute_composite_score(
            edge=0.20,
            confidence="HIGH",
            whale_signal=signal,
            recommended_side="YES",
        )
        assert cs.whale_component == pytest.approx(0.0)

    def test_aligned_matching_direction_gives_full(self):
        signal = _make_signal(aligned=True, direction="YES")
        cs = compute_composite_score(
            edge=0.20,
            confidence="HIGH",
            whale_signal=signal,
            recommended_side="YES",
        )
        assert cs.whale_component == pytest.approx(1.0)

    def test_aligned_opposite_direction_gives_half(self):
        signal = _make_signal(aligned=True, direction="NO")
        cs = compute_composite_score(
            edge=0.20,
            confidence="HIGH",
            whale_signal=signal,
            recommended_side="YES",
        )
        assert cs.whale_component == pytest.approx(0.5)

    def test_aligned_no_recommended_side_gives_half(self):
        # aligned but no recommended_side provided — direction comparison undefined
        signal = _make_signal(aligned=True, direction="YES")
        cs = compute_composite_score(
            edge=0.20,
            confidence="HIGH",
            whale_signal=signal,
            recommended_side=None,
        )
        assert cs.whale_component == pytest.approx(0.5)


# ---------------------------------------------------------------------------
# Total = weighted sum
# ---------------------------------------------------------------------------

class TestTotalScore:
    def test_total_is_weighted_sum_default_weights(self):
        cs = compute_composite_score(edge=0.20, confidence="HIGH")
        # edge=1.0*0.5 + conf=1.0*0.3 + whale=0.0*0.2
        expected = 1.0 * 0.5 + 1.0 * 0.3 + 0.0 * 0.2
        assert cs.total == pytest.approx(expected)

    def test_total_with_whale_aligned(self):
        signal = _make_signal(aligned=True, direction="YES")
        cs = compute_composite_score(
            edge=0.20,
            confidence="HIGH",
            whale_signal=signal,
            recommended_side="YES",
        )
        expected = 1.0 * 0.5 + 1.0 * 0.3 + 1.0 * 0.2
        assert cs.total == pytest.approx(expected)

    def test_total_partial_edge(self):
        cs = compute_composite_score(edge=0.10, confidence="MEDIUM")
        expected = 0.5 * 0.5 + 0.6 * 0.3 + 0.0 * 0.2
        assert cs.total == pytest.approx(expected)


# ---------------------------------------------------------------------------
# Custom weights
# ---------------------------------------------------------------------------

class TestCustomWeights:
    def test_custom_weights_applied(self):
        weights = {"edge": 0.7, "confidence": 0.2, "whale": 0.1}
        cs = compute_composite_score(
            edge=0.20,
            confidence="HIGH",
            weights=weights,
        )
        expected = 1.0 * 0.7 + 1.0 * 0.2 + 0.0 * 0.1
        assert cs.total == pytest.approx(expected)

    def test_default_weights_not_mutated(self):
        original = dict(DEFAULT_WEIGHTS)
        compute_composite_score(edge=0.10, confidence="LOW", weights={"edge": 1.0, "confidence": 0.0, "whale": 0.0})
        assert DEFAULT_WEIGHTS == original
