"""Unit tests for RulesEngine and Kelly sizing (RED phase)."""

from __future__ import annotations

import pytest

from scout.analysis.rules import RulesEngine, RulesResult
from scout.config import RulesConfig


def make_engine(balance: float = 1000.0, **kwargs) -> RulesEngine:
    """Helper: create RulesEngine with default config overriding given kwargs."""
    config = RulesConfig(**kwargs)
    return RulesEngine(config=config, balance=balance)


def passing_kwargs() -> dict:
    """Return kwargs that pass all rules with default config."""
    return dict(
        edge=0.10,
        confidence="HIGH",
        market_price=0.50,
        liquidity=10_000.0,
        hours_to_expiry=48,
        open_positions=3,
        ai_probability=60,
    )


class TestRulesResultDataclass:
    def test_is_dataclass(self):
        result = RulesResult(passed=True, failures=[], position_size_usd=10.0)
        assert result.passed is True
        assert result.failures == []
        assert result.position_size_usd == 10.0

    def test_failed_result(self):
        result = RulesResult(passed=False, failures=["edge too low"], position_size_usd=0.0)
        assert result.passed is False
        assert "edge too low" in result.failures


class TestAllRulesPass:
    def test_all_pass_returns_true(self):
        engine = make_engine()
        result = engine.evaluate(**passing_kwargs())
        assert result.passed is True
        assert result.failures == []

    def test_all_pass_returns_positive_position_size(self):
        engine = make_engine()
        result = engine.evaluate(**passing_kwargs())
        assert result.position_size_usd > 0.0


class TestLowConfidenceFails:
    def test_low_confidence_always_fails(self):
        engine = make_engine()
        kwargs = passing_kwargs()
        kwargs["confidence"] = "LOW"
        result = engine.evaluate(**kwargs)
        assert result.passed is False
        assert any("confidence" in f.lower() for f in result.failures)

    def test_medium_confidence_passes(self):
        engine = make_engine()
        kwargs = passing_kwargs()
        kwargs["confidence"] = "MEDIUM"
        result = engine.evaluate(**kwargs)
        assert result.passed is True


class TestEdgeRule:
    def test_edge_below_min_fails(self):
        engine = make_engine(min_edge=0.05)
        kwargs = passing_kwargs()
        kwargs["edge"] = 0.03
        result = engine.evaluate(**kwargs)
        assert result.passed is False
        assert any("edge" in f.lower() for f in result.failures)

    def test_edge_equal_to_min_passes(self):
        engine = make_engine(min_edge=0.05)
        kwargs = passing_kwargs()
        kwargs["edge"] = 0.05
        result = engine.evaluate(**kwargs)
        assert result.passed is True


class TestLiquidityRule:
    def test_low_liquidity_fails(self):
        engine = make_engine(min_liquidity=5_000.0)
        kwargs = passing_kwargs()
        kwargs["liquidity"] = 2_000.0
        result = engine.evaluate(**kwargs)
        assert result.passed is False
        assert any("liquidity" in f.lower() for f in result.failures)

    def test_exact_min_liquidity_passes(self):
        engine = make_engine(min_liquidity=5_000.0)
        kwargs = passing_kwargs()
        kwargs["liquidity"] = 5_000.0
        result = engine.evaluate(**kwargs)
        assert result.passed is True


class TestExpiryRule:
    def test_too_close_to_expiry_fails(self):
        engine = make_engine(min_hours_to_expiry=24)
        kwargs = passing_kwargs()
        kwargs["hours_to_expiry"] = 10
        result = engine.evaluate(**kwargs)
        assert result.passed is False
        assert any("expiry" in f.lower() or "hours" in f.lower() for f in result.failures)

    def test_exact_min_expiry_passes(self):
        engine = make_engine(min_hours_to_expiry=24)
        kwargs = passing_kwargs()
        kwargs["hours_to_expiry"] = 24
        result = engine.evaluate(**kwargs)
        assert result.passed is True


class TestOpenPositionsRule:
    def test_at_max_open_positions_fails(self):
        engine = make_engine(max_open_positions=10)
        kwargs = passing_kwargs()
        kwargs["open_positions"] = 10
        result = engine.evaluate(**kwargs)
        assert result.passed is False
        assert any("position" in f.lower() for f in result.failures)

    def test_below_max_open_positions_passes(self):
        engine = make_engine(max_open_positions=10)
        kwargs = passing_kwargs()
        kwargs["open_positions"] = 9
        result = engine.evaluate(**kwargs)
        assert result.passed is True


class TestMarketPriceRule:
    def test_price_too_high_fails(self):
        engine = make_engine(max_price=0.92)
        kwargs = passing_kwargs()
        kwargs["market_price"] = 0.95
        result = engine.evaluate(**kwargs)
        assert result.passed is False
        assert any("price" in f.lower() for f in result.failures)

    def test_price_too_low_fails(self):
        engine = make_engine(min_price=0.08)
        kwargs = passing_kwargs()
        kwargs["market_price"] = 0.03
        result = engine.evaluate(**kwargs)
        assert result.passed is False
        assert any("price" in f.lower() for f in result.failures)

    def test_price_at_max_passes(self):
        engine = make_engine(max_price=0.92)
        kwargs = passing_kwargs()
        kwargs["market_price"] = 0.92
        result = engine.evaluate(**kwargs)
        assert result.passed is True

    def test_price_at_min_passes(self):
        engine = make_engine(min_price=0.08)
        kwargs = passing_kwargs()
        kwargs["market_price"] = 0.08
        result = engine.evaluate(**kwargs)
        assert result.passed is True


class TestMultipleFailures:
    def test_multiple_failures_all_listed(self):
        engine = make_engine()
        kwargs = passing_kwargs()
        kwargs["edge"] = 0.01  # fails edge
        kwargs["liquidity"] = 100.0  # fails liquidity
        kwargs["confidence"] = "LOW"  # fails confidence
        result = engine.evaluate(**kwargs)
        assert result.passed is False
        assert len(result.failures) >= 3


class TestKellySizing:
    def test_kelly_positive_edge(self):
        engine = make_engine(balance=1000.0, max_trade_size=50.0, max_position_pct=0.10, min_trade_size=5.0)
        result = engine.evaluate(**passing_kwargs())
        assert result.passed is True
        assert result.position_size_usd > 0.0

    def test_kelly_capped_at_max_trade_size(self):
        # With very high edge and large balance, kelly should cap at max_trade_size
        engine = make_engine(balance=100_000.0, max_trade_size=50.0, max_position_pct=0.10, min_trade_size=5.0)
        kwargs = passing_kwargs()
        kwargs["edge"] = 0.40
        kwargs["ai_probability"] = 90
        kwargs["market_price"] = 0.50
        result = engine.evaluate(**kwargs)
        assert result.passed is True
        assert result.position_size_usd <= 50.0

    def test_kelly_capped_at_max_position_pct(self):
        # With small balance, max_position_pct should cap first
        engine = make_engine(balance=100.0, max_trade_size=50.0, max_position_pct=0.10, min_trade_size=1.0)
        result = engine.evaluate(**passing_kwargs())
        assert result.passed is True
        assert result.position_size_usd <= 10.0  # 10% of 100

    def test_kelly_zero_when_no_edge_in_prices(self):
        # ai_prob <= market_price means no edge
        engine = make_engine(balance=1000.0, min_trade_size=5.0, min_edge=0.001)
        kwargs = passing_kwargs()
        kwargs["ai_probability"] = 50
        kwargs["market_price"] = 0.55  # market higher than AI prob
        kwargs["edge"] = 0.10  # edge rule passes but kelly should return 0
        result = engine.evaluate(**kwargs)
        # Kelly should return 0 when ai_prob <= market_price
        assert result.position_size_usd == 0.0

    def test_kelly_zero_when_market_price_at_1(self):
        engine = make_engine(balance=1000.0, max_price=0.92, min_trade_size=5.0)
        kwargs = passing_kwargs()
        kwargs["market_price"] = 1.0
        # This will also fail max_price rule but tests the kelly guard
        result = engine.evaluate(**kwargs)
        # Position size should be 0
        assert result.position_size_usd == 0.0

    def test_kelly_below_min_returns_zero(self):
        # With tiny balance and large min_trade_size, kelly computed < min_trade_size → 0
        engine = make_engine(balance=10.0, max_trade_size=50.0, max_position_pct=0.10, min_trade_size=5.0)
        # 0.25 * kelly * 10 < 5 → returns 0
        result = engine.evaluate(**passing_kwargs())
        # Position size will either be 0 or small; verify 0 since kelly would be tiny
        assert result.position_size_usd == 0.0
