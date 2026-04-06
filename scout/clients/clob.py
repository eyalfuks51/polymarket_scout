"""CLOB API client for fetching Polymarket token prices."""

from __future__ import annotations

import logging

import httpx

from scout.models import TokenPrice
from scout.retry import with_retry

logger = logging.getLogger("scout.clients.clob")

_CLOB_BASE_URL = "https://clob.polymarket.com"


class ClobClient:
    """Async client for the Polymarket CLOB API.

    Provides midpoint and price data for individual tokens.
    IMPORTANT: Never calls /book endpoint — it returns stale data (DATA-04).
    """

    def __init__(self, base_url: str = _CLOB_BASE_URL) -> None:
        self._base_url = base_url
        self._http = httpx.AsyncClient(base_url=base_url, timeout=30.0)

    @with_retry()
    async def get_midpoint(self, token_id: str) -> float:
        """Fetch the midpoint price for a token.

        Args:
            token_id: The token identifier.

        Returns:
            Midpoint price as a float.
        """
        logger.info("Fetching midpoint for token %s", token_id)
        response = await self._http.get(
            "/midpoint",
            params={"token_id": token_id},
        )
        response.raise_for_status()
        data = response.json()
        price = float(data["mid"])
        logger.info("Midpoint for %s: %.4f", token_id, price)
        return price

    @with_retry()
    async def get_prices(self, token_id: str) -> TokenPrice:
        """Fetch price data for a token.

        Args:
            token_id: The token identifier.

        Returns:
            TokenPrice model with price and optional midpoint.
        """
        logger.info("Fetching prices for token %s", token_id)
        response = await self._http.get(
            "/prices",
            params={"token_id": token_id},
        )
        response.raise_for_status()
        data = response.json()
        token_price = TokenPrice(**data)
        logger.info("Prices for %s: price=%.4f", token_id, token_price.price)
        return token_price

    @with_retry()
    async def get_spread(self, token_id: str) -> float:
        """Fetch the bid/ask spread for a token.

        Returns spread as a float (e.g. 0.05 = 5 cents).

        Args:
            token_id: The token identifier.

        Returns:
            Spread as a float.
        """
        logger.info("Fetching spread for token %s", token_id)
        response = await self._http.get(
            "/spread",
            params={"token_id": token_id},
        )
        response.raise_for_status()
        data = response.json()
        spread = float(data["spread"])
        logger.info("Spread for %s: %.4f", token_id, spread)
        return spread

    async def close(self) -> None:
        """Close the underlying HTTP client."""
        await self._http.aclose()
