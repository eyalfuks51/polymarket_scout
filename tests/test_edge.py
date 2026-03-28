"""Unit tests for edge calculation (RED phase)."""

from __future__ import annotations

import pytest

from scout.analysis.edge import TAKER_FEE, calculate_edge


class TestTakerFee:
    def test_taker_fee_value(self):
        assert TAKER_FEE == 0.002


class TestCalculateEdge:
    def test_positive_edge(self):
        # AI prob 72%, market price 0.60 => 0.72 - 0.60 - 0.002 = 0.118
        result = calculate_edge(72, 0.60)
        assert abs(result - 0.118) < 1e-9

    def test_negative_edge(self):
        # AI prob 55%, market price 0.60 => 0.55 - 0.60 - 0.002 = -0.052
        result = calculate_edge(55, 0.60)
        assert result < 0

    def test_zero_edge(self):
        # AI prob 60.2%, market price 0.60 => 0.602 - 0.60 - 0.002 = 0.0
        result = calculate_edge(60, 0.598)
        assert abs(result - 0.0) < 1e-9

    def test_converts_pct_to_decimal(self):
        # Ensure AI prob integer 0-100 is divided by 100
        result = calculate_edge(80, 0.70)
        expected = 0.80 - 0.70 - 0.002
        assert abs(result - expected) < 1e-9

    def test_high_confidence_large_edge(self):
        result = calculate_edge(95, 0.50)
        expected = 0.95 - 0.50 - 0.002
        assert abs(result - expected) < 1e-9
