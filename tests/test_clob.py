"""Tests for CLOB API client."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch, MagicMock

import httpx
import pytest

from scout.models import TokenPrice


def _mock_response(json_data: dict | list, status_code: int = 200) -> httpx.Response:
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
# Test 1: ClobClient.get_midpoint returns float
# ---------------------------------------------------------------------------

class TestClobClientMidpoint:
    async def test_get_midpoint_returns_float(self) -> None:
        from scout.clients.clob import ClobClient

        mock_resp = _mock_response({"mid": 0.62})
        client = ClobClient()

        with patch.object(client._http, "get", new_callable=AsyncMock, return_value=mock_resp):
            result = await client.get_midpoint("token_abc")

        assert isinstance(result, float)
        assert result == 0.62


# ---------------------------------------------------------------------------
# Test 2: ClobClient.get_prices returns TokenPrice
# ---------------------------------------------------------------------------

class TestClobClientPrices:
    async def test_get_prices_returns_token_price(self) -> None:
        from scout.clients.clob import ClobClient

        mock_resp = _mock_response({
            "token_id": "token_abc",
            "price": 0.60,
            "midpoint": 0.62,
        })
        client = ClobClient()

        with patch.object(client._http, "get", new_callable=AsyncMock, return_value=mock_resp):
            result = await client.get_prices("token_abc")

        assert isinstance(result, TokenPrice)
        assert result.token_id == "token_abc"
        assert result.price == 0.60
        assert result.midpoint == 0.62


# ---------------------------------------------------------------------------
# Test 3: ClobClient never calls /book endpoint
# ---------------------------------------------------------------------------

class TestClobClientNoBook:
    async def test_never_calls_book(self) -> None:
        from scout.clients.clob import ClobClient

        mock_get = AsyncMock(return_value=_mock_response({"mid": 0.5}))
        client = ClobClient()

        with patch.object(client._http, "get", mock_get):
            await client.get_midpoint("tok1")

        # Verify no call to /book
        for call in mock_get.call_args_list:
            url = call.args[0] if call.args else ""
            assert "/book" not in str(url), f"Unexpected call to /book: {call}"


# ---------------------------------------------------------------------------
# Test 4: ClobClient retries on 500 and succeeds
# ---------------------------------------------------------------------------

class TestClobClientRetry:
    async def test_retries_on_500_and_succeeds(self) -> None:
        from scout.clients.clob import ClobClient

        fail_resp = _mock_response({}, status_code=500)
        ok_resp = _mock_response({"mid": 0.75})

        mock_get = AsyncMock(side_effect=[fail_resp, ok_resp])
        client = ClobClient()

        with patch.object(client._http, "get", mock_get), \
             patch("scout.retry.asyncio.sleep", new_callable=AsyncMock):
            result = await client.get_midpoint("tok_retry")

        assert result == 0.75
        assert mock_get.call_count == 2


# ---------------------------------------------------------------------------
# Test 5: ClobClient raises after max retries exhausted
# ---------------------------------------------------------------------------

class TestClobClientRetryExhausted:
    async def test_raises_after_max_retries(self) -> None:
        from scout.clients.clob import ClobClient

        fail_resp = _mock_response({}, status_code=500)
        mock_get = AsyncMock(return_value=fail_resp)
        client = ClobClient()

        with patch.object(client._http, "get", mock_get), \
             patch("scout.retry.asyncio.sleep", new_callable=AsyncMock), \
             pytest.raises(httpx.HTTPStatusError):
            await client.get_midpoint("tok_fail")

        assert mock_get.call_count == 3  # default max_attempts
