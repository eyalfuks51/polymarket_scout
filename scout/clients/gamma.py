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

    async def fetch_active_markets(self, max_pages: int = 5) -> list[Market]:
        """Fetch active, non-closed markets from the Gamma API.

        Paginates through up to max_pages pages of 100 markets each to
        cover diverse categories (sports, politics, crypto, culture, tech).

        Uses an in-memory TTL cache (5 min) to avoid excessive API calls
        during development and testing loops.

        Args:
            max_pages: Maximum number of pages to fetch (100 markets each).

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
        all_markets: list[Market] = []
        page_size = 100

        for page in range(max_pages):
            offset = page * page_size
            response = await self._fetch_page(offset, page_size)
            raw_markets: list[dict] = response.json()
            if not raw_markets:
                break
            all_markets.extend(Market(**m) for m in raw_markets)
            logger.info("Page %d: fetched %d markets (total: %d)", page + 1, len(raw_markets), len(all_markets))
            if len(raw_markets) < page_size:
                break

        logger.info("Fetched %d active markets total", len(all_markets))
        self._cache[cache_key] = (now, all_markets)
        return all_markets

    @with_retry()
    async def _fetch_page(self, offset: int, limit: int) -> httpx.Response:
        """Fetch a single page of markets with retry support."""
        response = await self._http.get(
            "/markets",
            params={"active": "true", "closed": "false", "limit": str(limit), "offset": str(offset)},
        )
        response.raise_for_status()
        return response

    async def fetch_active_markets_via_events(self, max_pages: int = 50) -> list[Market]:
        """Fetch active markets via the /events endpoint, which includes tag data.

        The /markets endpoint never returns tags in embedded events, making
        category extraction impossible. The /events endpoint returns events
        with a 'tags' array (list of {label, slug} dicts). This method
        fetches events, injects the event's first tag as category into each
        nested market dict, then parses Market objects.

        Markets nested under events have slightly different field shapes
        (no liquidityNum, no volume24hr) so we best-effort populate from
        available fields (volumeNum for volume, liquidityClob for liquidity).

        Args:
            max_pages: Maximum number of event pages to fetch (100 events each).

        Returns:
            List of validated Market objects with category populated from tags.
        """
        cache_key = "active_markets_via_events"
        now = time.monotonic()

        cached = self._cache.get(cache_key)
        if cached is not None:
            cached_time, cached_data = cached
            if now - cached_time < _CACHE_TTL_SECONDS:
                logger.info("Returning %d cached markets (events path)", len(cached_data))
                return cached_data

        logger.info("Fetching active markets via %s/events", self._base_url)
        all_markets: list[Market] = []
        page_size = 100
        _skipped_closed = 0

        for page in range(max_pages):
            offset = page * page_size
            response = await self._fetch_events_page(offset, page_size)
            raw_events: list[dict] = response.json()
            if not raw_events:
                break

            for event in raw_events:
                # Extract first tag slug as category from the event.
                # Slugs are stable identifiers that match FilterConfig.allowed_categories.
                tags = event.get("tags") or []
                category: str | None = None
                if tags and isinstance(tags, list):
                    first_tag = tags[0]
                    if isinstance(first_tag, dict):
                        category = first_tag.get("slug") or first_tag.get("label") or None
                    elif isinstance(first_tag, str):
                        category = first_tag

                nested_markets: list[dict] = event.get("markets") or []
                for m in nested_markets:
                    if not isinstance(m, dict):
                        continue

                    # Skip closed/resolved markets before parsing — prevents 50%+
                    # fetch failures from entering the pipeline at all.
                    if m.get("closed") is True or m.get("active") is False:
                        logger.debug(
                            "Skipping closed/inactive market conditionId=%s",
                            m.get("conditionId", "<unknown>"),
                        )
                        _skipped_closed += 1
                        continue

                    # Skip markets with a past endDate
                    raw_end = m.get("endDate")
                    if raw_end:
                        try:
                            end_dt = datetime.fromisoformat(
                                raw_end.replace("Z", "+00:00")
                            )
                            if end_dt.tzinfo is None:
                                end_dt = end_dt.replace(tzinfo=timezone.utc)
                            if end_dt < datetime.now(timezone.utc):
                                logger.debug(
                                    "Skipping expired market conditionId=%s endDate=%s",
                                    m.get("conditionId", "<unknown>"),
                                    raw_end,
                                )
                                _skipped_closed += 1
                                continue
                        except (ValueError, TypeError):
                            pass  # Malformed date — let Market parser handle it

                    # Inject category and normalize field names for Market parsing.
                    # Markets from /events use different field names than /markets.
                    m_enriched = dict(m)
                    if category and not m_enriched.get("category"):
                        m_enriched["category"] = category
                    # Inject event tags into a synthetic events[] so Market validator
                    # can also extract category via the standard path if needed.
                    if not m_enriched.get("events"):
                        m_enriched["events"] = [{"tags": tags}]
                    # Normalize missing aliased fields
                    if "liquidityNum" not in m_enriched:
                        m_enriched["liquidityNum"] = m_enriched.get("liquidityClob", 0.0)
                    if "volume24hr" not in m_enriched:
                        m_enriched["volume24hr"] = 0.0  # not available from events endpoint

                    try:
                        all_markets.append(Market(**m_enriched))
                    except Exception as exc:  # noqa: BLE001
                        logger.debug(
                            "Skipping malformed market from events endpoint: %s", exc
                        )

            logger.info(
                "Events page %d: fetched %d events (total markets: %d)",
                page + 1, len(raw_events), len(all_markets),
            )
            if len(raw_events) < page_size:
                break

        logger.info(
            "Fetched %d active markets via events endpoint (skipped_closed=%d)",
            len(all_markets),
            _skipped_closed,
        )
        self._cache[cache_key] = (now, all_markets)
        return all_markets

    @with_retry()
    async def _fetch_events_page(self, offset: int, limit: int) -> httpx.Response:
        """Fetch a single page of events with retry support."""
        response = await self._http.get(
            "/events",
            params={"active": "true", "closed": "false", "limit": str(limit), "offset": str(offset)},
        )
        response.raise_for_status()
        return response

    @with_retry()
    async def fetch_market_by_condition(self, condition_id: str) -> Market | None:
        """Fetch a single market by its condition_id.

        Does NOT use the in-memory cache — resolution checks need fresh data.
        If the /markets endpoint returns no category (common), a follow-up
        call to /events is made to extract the tag slug — matching the
        enrichment that scan_markets already performs.

        Args:
            condition_id: The market's condition_id.

        Returns:
            Market object if found, None if no market matches.
        """
        response = await self._http.get(
            "/markets",
            params={"condition_ids": condition_id},
        )
        response.raise_for_status()
        raw_markets: list[dict] = response.json()
        if not raw_markets:
            return None
        raw = raw_markets[0]
        market = Market(**raw)

        # /markets never includes event tags — fetch category from /events
        if market.category is None:
            category = await self._fetch_category_from_events(condition_id, raw_market=raw)
            if category:
                market.category = category

        return market

    async def _fetch_category_from_events(self, condition_id: str, raw_market: dict | None = None) -> str | None:
        """Look up the event-level tag slug for a market's condition_id.

        The /markets endpoint embeds events without tags. This method extracts
        the event ID from the embedded events array, then fetches /events/<id>
        which does include the full tags list.
        """
        try:
            # Extract event ID from the raw market response's embedded events
            event_id: str | None = None
            if raw_market:
                embedded_events = raw_market.get("events") or []
                if embedded_events and isinstance(embedded_events[0], dict):
                    event_id = str(embedded_events[0].get("id", ""))

            if not event_id:
                return None

            response = await self._http.get(f"/events/{event_id}")
            response.raise_for_status()
            event = response.json()

            tags = event.get("tags") or []
            if tags and isinstance(tags, list):
                first_tag = tags[0]
                if isinstance(first_tag, dict):
                    return first_tag.get("slug") or first_tag.get("label") or None
                if isinstance(first_tag, str):
                    return first_tag
        except Exception:  # noqa: BLE001
            logger.debug("_fetch_category_from_events: failed for %s", condition_id)

        return None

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
        max_expiry = now + timedelta(days=config.max_days_to_expiry)
        result: list[Market] = []

        # Diagnostic: log actual values to help tune thresholds
        if markets:
            vols = sorted([m.volume_24h for m in markets], reverse=True)
            liqs = sorted([m.liquidity for m in markets], reverse=True)
            logger.info(
                "Market stats — top5 vol24h: %s | top5 liq: %s",
                [round(v, 1) for v in vols[:5]],
                [round(l, 1) for l in liqs[:5]],
            )

        skipped_volume = 0
        skipped_liquidity = 0
        skipped_too_soon = 0
        skipped_too_far = 0
        skipped_price = 0

        for market in markets:
            if market.volume_24h < config.min_volume_24h:
                skipped_volume += 1
                continue
            if market.liquidity < config.min_liquidity:
                skipped_liquidity += 1
                continue
            if market.end_date is None or market.end_date < min_expiry:
                skipped_too_soon += 1
                continue
            if market.end_date > max_expiry:
                skipped_too_far += 1
                continue

            # Check price bounds: ALL tokens must be within bounds
            prices = [t.price for t in market.tokens]
            if not prices:
                continue
            if any(p < config.min_price or p > config.max_price for p in prices):
                skipped_price += 1
                continue

            result.append(market)

        logger.info(
            "Filter breakdown: vol=%d, liq=%d, too_soon=%d, too_far=%d, price=%d",
            skipped_volume,
            skipped_liquidity,
            skipped_too_soon,
            skipped_too_far,
            skipped_price,
        )

        logger.info(
            "Filtered %d -> %d markets (vol>=%.0f, liq>=%.0f, hrs>=%d, days<=%d, price %.2f-%.2f)",
            len(markets),
            len(result),
            config.min_volume_24h,
            config.min_liquidity,
            config.min_hours_to_expiry,
            config.max_days_to_expiry,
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
