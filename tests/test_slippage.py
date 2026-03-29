"""Unit tests for slippage model (RED phase)."""

from __future__ import annotations

import pytest

from scout.trading.slippage import apply_slippage, estimate_slippage


class TestEstimateSlippage:
    def test_small_trade_deep_liquidity_minimal_slippage(self):
        """Small trade vs deep liquidity returns close to minimum slippage."""
        result = estimate_slippage(size_usd=10.0, liquidity=100_000.0)
        assert abs(result - 0.01) < 0.001  # ~0.01

    def test_large_trade_shallow_liquidity_max_slippage(self):
        """Large trade vs very shallow liquidity hits the 0.03 ceiling cap."""
        # size/liquidity=1.0 → raw=0.03, exactly at ceiling
        result = estimate_slippage(size_usd=5_000.0, liquidity=5_000.0)
        assert result == pytest.approx(0.03)

    def test_slippage_always_at_least_floor(self):
        """Floor is 0.01 — slippage never goes below."""
        result = estimate_slippage(size_usd=0.0, liquidity=1_000_000.0)
        assert result >= 0.01

    def test_slippage_never_exceeds_ceiling(self):
        """Ceiling is 0.03 — slippage never goes above."""
        result = estimate_slippage(size_usd=10_000.0, liquidity=100.0)
        assert result <= 0.03

    def test_formula_midpoint(self):
        """Verify formula: 0.01 + 0.02 * (size/liquidity)."""
        # size=10, liquidity=1000 → 0.01 + 0.02 * 0.01 = 0.0102
        result = estimate_slippage(size_usd=10.0, liquidity=1_000.0)
        assert result == pytest.approx(0.01 + 0.02 * (10.0 / 1_000.0))

    def test_zero_liquidity_returns_max_slippage(self):
        """Guard against division by zero: zero liquidity returns max (0.03)."""
        result = estimate_slippage(size_usd=10.0, liquidity=0.0)
        assert result == 0.03

    def test_negative_liquidity_returns_max_slippage(self):
        """Guard against negative liquidity: returns max (0.03)."""
        result = estimate_slippage(size_usd=10.0, liquidity=-1.0)
        assert result == 0.03

    def test_return_type_is_float(self):
        result = estimate_slippage(size_usd=10.0, liquidity=10_000.0)
        assert isinstance(result, float)


class TestApplySlippage:
    def test_yes_side_increases_price(self):
        """Buying YES: entry price = market_price + slippage."""
        result = apply_slippage(market_price=0.50, side="YES", slippage=0.02)
        assert result == pytest.approx(0.52)

    def test_no_side_also_increases_price(self):
        """Buying NO shares: also a worse fill (price increases)."""
        result = apply_slippage(market_price=0.50, side="NO", slippage=0.02)
        assert result == pytest.approx(0.52)

    def test_result_clamped_to_max_0_99(self):
        """Entry price must not exceed 0.99."""
        result = apply_slippage(market_price=0.98, side="YES", slippage=0.03)
        assert result <= 0.99

    def test_result_clamped_to_min_0_01(self):
        """Entry price must not go below 0.01 (degenerate case)."""
        result = apply_slippage(market_price=0.005, side="YES", slippage=0.01)
        assert result >= 0.01

    def test_normal_yes_entry_price_in_range(self):
        """Standard YES trade: entry price in (0, 1)."""
        result = apply_slippage(market_price=0.65, side="YES", slippage=0.015)
        assert 0.01 <= result <= 0.99

    def test_return_type_is_float(self):
        result = apply_slippage(market_price=0.50, side="YES", slippage=0.01)
        assert isinstance(result, float)
