"""Gamma API client for scanning and filtering Polymarket markets."""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone, timedelta

import httpx

from scout.config import RulesConfig
from scout.models import Market
from scout.retry import with_retry

logger = logging.getLogger("scout.clients.gamma")

_GAMMA_BASE_URL = "https://gamma-api.polymarket.com"
_CACHE_TTL_SECONDS = 300  # 5 minutes


class GammaClient:
    """Async client for the Polymarket Gamma API.

    Fetches active markets and applies configurable filters for volume,
    liquidity, expiry, and price bounds.  Results are cached in-memory
    with a 5-minute TTL.
    """

    def __init__(self, base_url: str = _GAMMA_BASE_URL) -> None:
        self._base_url = base_url
        self._http = httpx.AsyncClient(base_url=base_url, timeout=30.0)
        self._cache: dict[str, tuple[float, list[Market]]] = {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @with_retry()
    async def fetch_active_markets(self) -> list[Market]:
        """Fetch active, non-closed markets from the Gamma API.

        Uses an in-memory TTL cache (5 min) to avoid excessive API calls
        during development and testing loops.

        Returns:
            List of validated Market objects.
        """
        cache_key = "active_markets"
        now = time.monotonic()

        cached = self._cache.get(cache_key)
        if cached is not None:
            cached_time, cached_data = cached
            if now - cached_time < _CACHE_TTL_SECONDS:
                logger.info("Returning %d cached markets", len(cached_data))
                return cached_data

        logger.info("Fetching active markets from %s/markets", self._base_url)
        response = await self._http.get(
            "/markets",
            params={"active": "true", "closed": "false"},
        )
        response.raise_for_status()

        raw_markets: list[dict] = response.json()
        markets = [Market(**m) for m in raw_markets]
        logger.info("Fetched %d active markets", len(markets))

        self._cache[cache_key] = (now, markets)
        return markets

    @with_retry()
    async def fetch_market_by_condition(self, condition_id: str) -> Market | None:
        """Fetch a single market by its condition_id.

        Does NOT use the in-memory cache — resolution checks need fresh data.

        Args:
            condition_id: The market's condition_id.

        Returns:
            Market object if found, None if no market matches.
        """
        response = await self._http.get(
            "/markets",
            params={"condition_id": condition_id},
        )
        response.raise_for_status()
        raw_markets: list[dict] = response.json()
        if not raw_markets:
            return None
        return Market(**raw_markets[0])

    @staticmethod
    def filter_markets(markets: list[Market], config: RulesConfig) -> list[Market]:
        """Filter markets by volume, liquidity, expiry, and price bounds.

        Args:
            markets: List of Market objects to filter.
            config: RulesConfig with threshold values.

        Returns:
            Filtered list of Market objects meeting all criteria.
        """
        now = datetime.now(timezone.utc)
        min_expiry = now + timedelta(hours=config.min_hours_to_expiry)
        result: list[Market] = []

        for market in markets:
            if market.volume_24h < config.min_volume_24h:
                continue
            if market.liquidity < config.min_liquidity:
                continue
            if market.end_date < min_expiry:
                continue

            # Check price bounds: ALL tokens must be within bounds
            prices = [t.price for t in market.tokens]
            if not prices:
                continue
            if any(p < config.min_price or p > config.max_price for p in prices):
                continue

            result.append(market)

        logger.info(
            "Filtered %d -> %d markets (vol>=%.0f, liq>=%.0f, hrs>=%d, price %.2f-%.2f)",
            len(markets),
            len(result),
            config.min_volume_24h,
            config.min_liquidity,
            config.min_hours_to_expiry,
            config.min_price,
            config.max_price,
        )
        return result

    async def get_filtered_markets(self, config: RulesConfig | None = None) -> list[Market]:
        """Convenience method: fetch active markets then apply filters.

        Args:
            config: Optional RulesConfig. Uses defaults if not provided.

        Returns:
            Filtered list of Market objects.
        """
        if config is None:
            config = RulesConfig()
        markets = await self.fetch_active_markets()
        return self.filter_markets(markets, config)

    async def close(self) -> None:
        """Close the underlying HTTP client."""
        await self._http.aclose()
