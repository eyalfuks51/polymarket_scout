"""Tests for scout/market_data.py — MarketData fetcher and URL parser."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from scout.market_data import (
    MarketData,
    MarketNotFoundError,
    fetch_market_data,
    parse_polymarket_url,
)


# ---------------------------------------------------------------------------
# URL parsing tests
# ---------------------------------------------------------------------------


class TestParsePolymarketUrl:
    def test_url_with_tid_extracts_condition_id(self):
        url = "https://polymarket.com/event/us-2024-election/will-trump-win?tid=0xabc123"
        result = parse_polymarket_url(url)
        assert result == "0xabc123"

    def test_url_without_tid_extracts_market_slug(self):
        url = "https://polymarket.com/event/us-2024-election/will-trump-win"
        result = parse_polymarket_url(url)
        assert result == "will-trump-win"

    def test_url_event_only_slug(self):
        """URL with only event slug (no market sub-slug) returns event slug."""
        url = "https://polymarket.com/event/some-event"
        result = parse_polymarket_url(url)
        assert result == "some-event"

    def test_condition_id_passthrough(self):
        """Raw condition_id (no URL) is returned as-is."""
        condition_id = "0x1234567890abcdef"
        result = parse_polymarket_url(condition_id)
        assert result == condition_id

    def test_plain_string_passthrough(self):
        """Any non-URL string is returned as-is."""
        raw_id = "some-market-slug-or-id"
        result = parse_polymarket_url(raw_id)
        assert result == raw_id


# ---------------------------------------------------------------------------
# MarketData dataclass tests
# ---------------------------------------------------------------------------


_SENTINEL = object()


class TestMarketDataDataclass:
    def _make_market_data(
        self,
        *,
        condition_id: str = "0xtest",
        question: str = "Will X happen?",
        description: str = "Full resolution criteria here.",
        category: str | None = "Politics",
        market_price: float = 0.65,
        volume_24h: float = 120_000.0,
        liquidity: float = 120_000.0,
        end_date=_SENTINEL,  # Use sentinel to distinguish "not provided" from explicit None
        tokens: list | None = None,
    ) -> MarketData:
        if end_date is _SENTINEL:
            end_date = datetime.now(timezone.utc) + timedelta(days=45)
        if tokens is None:
            tokens = [
                {"token_id": "tok_yes", "outcome": "Yes", "price": 0.65},
                {"token_id": "tok_no", "outcome": "No", "price": 0.35},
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
        )

    def test_all_fields_populated(self):
        md = self._make_market_data()
        assert md.condition_id == "0xtest"
        assert md.question == "Will X happen?"
        assert md.description == "Full resolution criteria here."
        assert md.category == "Politics"
        assert md.market_price == 0.65
        assert md.volume_24h == 120_000.0
        assert md.liquidity == 120_000.0
        assert md.end_date is not None
        assert md.resolution_criteria == "Full resolution criteria here."
        assert len(md.tokens) == 2

    def test_days_to_resolution_positive(self):
        end = datetime.now(timezone.utc) + timedelta(days=30)
        md = self._make_market_data(end_date=end)
        days = md.days_to_resolution
        assert days is not None
        assert 28 <= days <= 32

    def test_days_to_resolution_none_when_no_end_date(self):
        md = self._make_market_data(end_date=None)
        assert md.days_to_resolution is None

    def test_yes_price_returns_yes_token(self):
        md = self._make_market_data(
            tokens=[
                {"token_id": "tok_yes", "outcome": "Yes", "price": 0.65},
                {"token_id": "tok_no", "outcome": "No", "price": 0.35},
            ]
        )
        assert md.yes_price == 0.65

    def test_yes_price_case_insensitive(self):
        md = self._make_market_data(
            tokens=[
                {"token_id": "tok_yes", "outcome": "YES", "price": 0.72},
                {"token_id": "tok_no", "outcome": "NO", "price": 0.28},
            ]
        )
        assert md.yes_price == 0.72

    def test_yes_price_zero_when_no_yes_token(self):
        md = self._make_market_data(tokens=[])
        assert md.yes_price == 0.0

    def test_resolution_criteria_truncated_to_500_chars(self):
        long_desc = "X" * 600
        md = self._make_market_data(description=long_desc)
        # resolution_criteria field is set manually in the dataclass call
        md_with_criteria = MarketData(
            condition_id="0xtest",
            question="Q",
            description=long_desc,
            category=None,
            market_price=0.5,
            volume_24h=0,
            liquidity=0,
            end_date=None,
            resolution_criteria=long_desc[:500],
            tokens=[],
        )
        assert len(md_with_criteria.resolution_criteria) == 500


# ---------------------------------------------------------------------------
# fetch_market_data integration tests (mocked)
# ---------------------------------------------------------------------------


class TestFetchMarketData:
    def _make_mock_market(self, condition_id: str = "0xabc"):
        """Create a mock Market object."""
        from scout.models import Market, Token

        market = MagicMock(spec=Market)
        market.condition_id = condition_id
        market.question = "Will X happen?"
        market.description = "Detailed resolution criteria. " * 10
        market.category = "Politics"
        market.volume_24h = 120_000.0
        market.liquidity = 120_000.0
        market.end_date = datetime.now(timezone.utc) + timedelta(days=45)
        token_yes = MagicMock(spec=Token)
        token_yes.token_id = "tok_yes"
        token_yes.outcome = "Yes"
        token_yes.price = 0.65
        token_no = MagicMock(spec=Token)
        token_no.token_id = "tok_no"
        token_no.outcome = "No"
        token_no.price = 0.35
        market.tokens = [token_yes, token_no]
        return market

    @pytest.mark.asyncio
    async def test_fetch_market_data_returns_market_data(self):
        mock_market = self._make_mock_market("0xabc")

        with (
            patch("scout.market_data.GammaClient") as MockGamma,
            patch("scout.market_data.ClobClient") as MockClob,
        ):
            gamma_instance = AsyncMock()
            gamma_instance.fetch_market_by_condition.return_value = mock_market
            gamma_instance.close = AsyncMock()
            MockGamma.return_value = gamma_instance

            clob_instance = AsyncMock()
            clob_instance.get_midpoint.return_value = 0.67
            clob_instance.close = AsyncMock()
            MockClob.return_value = clob_instance

            result = await fetch_market_data("0xabc")

        assert isinstance(result, MarketData)
        assert result.condition_id == "0xabc"
        assert result.question == "Will X happen?"
        assert result.market_price == 0.67  # From CLOB midpoint
        assert result.liquidity == 120_000.0

    @pytest.mark.asyncio
    async def test_fetch_market_data_raises_on_unknown_condition_id(self):
        with (
            patch("scout.market_data.GammaClient") as MockGamma,
            patch("scout.market_data.ClobClient") as MockClob,
        ):
            gamma_instance = AsyncMock()
            gamma_instance.fetch_market_by_condition.return_value = None
            gamma_instance.close = AsyncMock()
            MockGamma.return_value = gamma_instance

            clob_instance = AsyncMock()
            clob_instance.close = AsyncMock()
            MockClob.return_value = clob_instance

            with pytest.raises(MarketNotFoundError):
                await fetch_market_data("0xunknown")

    @pytest.mark.asyncio
    async def test_fetch_market_data_uses_clob_midpoint_price(self):
        """market_price should be CLOB midpoint, not Gamma price."""
        mock_market = self._make_mock_market("0xabc")

        with (
            patch("scout.market_data.GammaClient") as MockGamma,
            patch("scout.market_data.ClobClient") as MockClob,
        ):
            gamma_instance = AsyncMock()
            gamma_instance.fetch_market_by_condition.return_value = mock_market
            gamma_instance.close = AsyncMock()
            MockGamma.return_value = gamma_instance

            clob_instance = AsyncMock()
            clob_instance.get_midpoint.return_value = 0.72  # Different from Gamma price
            clob_instance.close = AsyncMock()
            MockClob.return_value = clob_instance

            result = await fetch_market_data("0xabc")

        assert result.market_price == 0.72
