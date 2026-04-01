"""Tests for Gamma API client and Market model."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, patch, MagicMock

import httpx
import pytest

from scout.models import Market, Token, TokenPrice
from scout.config import RulesConfig


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_token(token_id: str = "tok_yes", outcome: str = "Yes", price: float = 0.55) -> dict:
    return {"token_id": token_id, "outcome": outcome, "price": price}


def _make_market(
    condition_id: str = "cond_1",
    question: str = "Will X happen?",
    volume_24h: float = 20_000.0,
    liquidity: float = 10_000.0,
    end_date: str | None = None,
    tokens: list[dict] | None = None,
    active: bool = True,
    slug: str | None = "will-x-happen",
) -> dict:
    if end_date is None:
        # 48 hours from now by default
        end_date = (datetime.now(timezone.utc) + timedelta(hours=48)).isoformat()
    if tokens is None:
        tokens = [_make_token(), _make_token("tok_no", "No", 0.45)]
    return {
        "condition_id": condition_id,
        "question": question,
        "description": "Test market",
        "category": "crypto",
        "volume_24h": volume_24h,
        "liquidity": liquidity,
        "end_date": end_date,
        "tokens": tokens,
        "active": active,
        "slug": slug,
    }


def _mock_response(json_data: list | dict, status_code: int = 200) -> httpx.Response:
    """Create a mock httpx.Response."""
    response = MagicMock(spec=httpx.Response)
    response.status_code = status_code
    response.json.return_value = json_data
    response.raise_for_status = MagicMock()
    if status_code >= 400:
        response.raise_for_status.side_effect = httpx.HTTPStatusError(
            message=f"HTTP {status_code}",
            request=MagicMock(),
            response=response,
        )
    return response


# ---------------------------------------------------------------------------
# Test 1: Market model validates with all required fields
# ---------------------------------------------------------------------------

class TestMarketModel:
    def test_market_validates_required_fields(self) -> None:
        data = _make_market()
        market = Market(**data)
        assert market.condition_id == "cond_1"
        assert market.question == "Will X happen?"
        assert market.description == "Test market"
        assert market.volume_24h == 20_000.0
        assert market.liquidity == 10_000.0
        assert market.active is True
        assert len(market.tokens) == 2
        assert market.tokens[0].token_id == "tok_yes"

    def test_token_model_validates(self) -> None:
        token = Token(token_id="abc", outcome="Yes", price=0.65)
        assert token.token_id == "abc"
        assert token.price == 0.65

    def test_category_extracted_from_events_tags(self) -> None:
        """Market validator extracts category slug from events[0].tags when absent."""
        data = {
            "conditionId": "0xtest",
            "question": "Will X happen?",
            "description": "Test",
            "clobTokenIds": '["tok1", "tok2"]',
            "outcomes": '["Yes", "No"]',
            "outcomePrices": '["0.6", "0.4"]',
            "volume24hr": 0.0,
            "liquidityNum": 0.0,
            "events": [
                {
                    "tags": [
                        {"label": "Politics", "slug": "politics"},
                        {"label": "France", "slug": "france"},
                    ]
                }
            ],
        }
        market = Market(**data)
        assert market.category == "politics"

    def test_category_extracted_uses_first_tag_slug(self) -> None:
        """Market validator uses slug (not label) from first events[0].tags entry."""
        data = {
            "conditionId": "0xtest2",
            "question": "Will Y happen?",
            "description": "",
            "clobTokenIds": '["tok1", "tok2"]',
            "outcomes": '["Yes", "No"]',
            "outcomePrices": '["0.5", "0.5"]',
            "volume24hr": 0.0,
            "liquidityNum": 0.0,
            "events": [
                {
                    "tags": [
                        {"label": "Geopolitics", "slug": "geopolitics"},
                    ]
                }
            ],
        }
        market = Market(**data)
        assert market.category == "geopolitics"

    def test_category_not_overwritten_when_already_set(self) -> None:
        """Existing top-level category is preserved over events[] tags."""
        data = {
            "conditionId": "0xtest3",
            "question": "Will Z happen?",
            "description": "",
            "category": "sports",
            "clobTokenIds": '["tok1", "tok2"]',
            "outcomes": '["Yes", "No"]',
            "outcomePrices": '["0.5", "0.5"]',
            "volume24hr": 0.0,
            "liquidityNum": 0.0,
            "events": [
                {
                    "tags": [
                        {"label": "Politics", "slug": "politics"},
                    ]
                }
            ],
        }
        market = Market(**data)
        assert market.category == "sports"

    def test_category_none_when_no_events_tags(self) -> None:
        """Category remains None when events[] has no tags."""
        data = {
            "conditionId": "0xtest4",
            "question": "Will W happen?",
            "description": "",
            "clobTokenIds": '["tok1", "tok2"]',
            "outcomes": '["Yes", "No"]',
            "outcomePrices": '["0.5", "0.5"]',
            "volume24hr": 0.0,
            "liquidityNum": 0.0,
            "events": [{"tags": None}],
        }
        market = Market(**data)
        assert market.category is None


# ---------------------------------------------------------------------------
# Test 2: GammaClient.fetch_active_markets returns list of Market objects
# ---------------------------------------------------------------------------

class TestGammaClientFetch:
    async def test_fetch_active_markets_returns_market_list(self) -> None:
        from scout.clients.gamma import GammaClient

        raw = [_make_market(), _make_market(condition_id="cond_2")]
        mock_resp = _mock_response(raw)

        client = GammaClient()
        with patch.object(client._http, "get", new_callable=AsyncMock, return_value=mock_resp):
            client._cache.clear()  # ensure no cache
            markets = await client.fetch_active_markets()

        assert len(markets) == 2
        assert all(isinstance(m, Market) for m in markets)
        assert markets[0].condition_id == "cond_1"


# ---------------------------------------------------------------------------
# Tests 3-6: GammaClient.filter_markets
# ---------------------------------------------------------------------------

class TestGammaClientFilter:
    def _default_config(self) -> RulesConfig:
        return RulesConfig()

    def test_filter_removes_below_volume(self) -> None:
        from scout.clients.gamma import GammaClient

        config = self._default_config()
        low_vol = Market(**_make_market(volume_24h=100.0))
        high_vol = Market(**_make_market(condition_id="c2", volume_24h=50_000.0))

        result = GammaClient.filter_markets([low_vol, high_vol], config)
        assert len(result) == 1
        assert result[0].condition_id == "c2"

    def test_filter_removes_below_liquidity(self) -> None:
        from scout.clients.gamma import GammaClient

        config = self._default_config()
        low_liq = Market(**_make_market(liquidity=100.0))
        high_liq = Market(**_make_market(condition_id="c2", liquidity=50_000.0))

        result = GammaClient.filter_markets([low_liq, high_liq], config)
        assert len(result) == 1
        assert result[0].condition_id == "c2"

    def test_filter_removes_expiring_soon(self) -> None:
        from scout.clients.gamma import GammaClient

        config = self._default_config()
        # Expires in 2 hours — below 24h threshold
        soon = datetime.now(timezone.utc) + timedelta(hours=2)
        expiring = Market(**_make_market(end_date=soon.isoformat()))
        # Expires in 72 hours — fine
        later = datetime.now(timezone.utc) + timedelta(hours=72)
        ok_market = Market(**_make_market(condition_id="c2", end_date=later.isoformat()))

        result = GammaClient.filter_markets([expiring, ok_market], config)
        assert len(result) == 1
        assert result[0].condition_id == "c2"

    def test_filter_removes_price_outside_bounds(self) -> None:
        from scout.clients.gamma import GammaClient

        config = self._default_config()  # min_price=0.08, max_price=0.92

        # Token price 0.02 — below min
        dust = Market(**_make_market(
            tokens=[_make_token(price=0.02), _make_token("tok_no", "No", 0.98)],
        ))
        # Token price 0.97 — above max
        certain = Market(**_make_market(
            condition_id="c2",
            tokens=[_make_token(price=0.97), _make_token("tok_no", "No", 0.03)],
        ))
        # Token price 0.55 — within bounds
        good = Market(**_make_market(
            condition_id="c3",
            tokens=[_make_token(price=0.55), _make_token("tok_no", "No", 0.45)],
        ))

        result = GammaClient.filter_markets([dust, certain, good], config)
        assert len(result) == 1
        assert result[0].condition_id == "c3"


# ---------------------------------------------------------------------------
# Test 7: TTL cache
# ---------------------------------------------------------------------------

class TestGammaClientCache:
    async def test_ttl_cache_returns_cached_on_second_call(self) -> None:
        from scout.clients.gamma import GammaClient

        raw = [_make_market()]
        mock_resp = _mock_response(raw)
        mock_get = AsyncMock(return_value=mock_resp)

        client = GammaClient()
        client._cache.clear()

        with patch.object(client._http, "get", mock_get):
            first = await client.fetch_active_markets()
            second = await client.fetch_active_markets()

        # HTTP should only be called once (second call uses cache)
        assert mock_get.call_count == 1
        assert first == second


# ---------------------------------------------------------------------------
# Tests 8-11: GammaClient.fetch_market_by_condition + winning_outcome field
# ---------------------------------------------------------------------------

class TestFetchMarketByCondition:
    async def test_fetch_market_by_condition_returns_market(self) -> None:
        """fetch_market_by_condition returns a Market when API returns one result."""
        from scout.clients.gamma import GammaClient

        raw = [_make_market(condition_id="cond_abc")]
        mock_resp = _mock_response(raw)

        client = GammaClient()
        with patch.object(client._http, "get", new_callable=AsyncMock, return_value=mock_resp):
            result = await client.fetch_market_by_condition("cond_abc")

        assert result is not None
        assert isinstance(result, Market)
        assert result.condition_id == "cond_abc"

    async def test_fetch_market_by_condition_returns_none_when_empty(self) -> None:
        """fetch_market_by_condition returns None when API returns empty list."""
        from scout.clients.gamma import GammaClient

        mock_resp = _mock_response([])

        client = GammaClient()
        with patch.object(client._http, "get", new_callable=AsyncMock, return_value=mock_resp):
            result = await client.fetch_market_by_condition("unknown_id")

        assert result is None

    async def test_fetch_market_by_condition_uses_correct_query_param(self) -> None:
        """fetch_market_by_condition calls GET /markets?condition_id=<id>."""
        from scout.clients.gamma import GammaClient

        raw = [_make_market(condition_id="cond_xyz")]
        mock_resp = _mock_response(raw)
        mock_get = AsyncMock(return_value=mock_resp)

        client = GammaClient()
        with patch.object(client._http, "get", mock_get):
            await client.fetch_market_by_condition("cond_xyz")

        mock_get.assert_called_once_with(
            "/markets",
            params={"condition_ids": "cond_xyz"},
        )

    async def test_fetch_market_by_condition_populates_winning_outcome(self) -> None:
        """fetch_market_by_condition populates winning_outcome from API response."""
        from scout.clients.gamma import GammaClient

        market_data = _make_market(condition_id="cond_resolved")
        market_data["winning_outcome"] = "YES"
        mock_resp = _mock_response([market_data])

        client = GammaClient()
        with patch.object(client._http, "get", new_callable=AsyncMock, return_value=mock_resp):
            result = await client.fetch_market_by_condition("cond_resolved")

        assert result is not None
        assert result.winning_outcome == "YES"


class TestMarketWinningOutcome:
    def test_winning_outcome_defaults_to_none(self) -> None:
        """Market.winning_outcome defaults to None for active markets."""
        market = Market(
            condition_id="abc",
            question="Q",
            description="D",
            end_date="2026-01-01T00:00:00Z",
        )
        assert market.winning_outcome is None

    def test_winning_outcome_set_to_yes(self) -> None:
        """Market.winning_outcome can be set to 'YES' for resolved markets."""
        market = Market(
            condition_id="abc",
            question="Q",
            description="D",
            end_date="2026-01-01T00:00:00Z",
            winning_outcome="YES",
        )
        assert market.winning_outcome == "YES"

    def test_winning_outcome_set_to_no(self) -> None:
        """Market.winning_outcome can be set to 'NO' for resolved markets."""
        market = Market(
            condition_id="abc",
            question="Q",
            description="D",
            end_date="2026-01-01T00:00:00Z",
            winning_outcome="NO",
        )
        assert market.winning_outcome == "NO"
