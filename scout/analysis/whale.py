"""Whale trade tracker — fetches large trades from Polymarket Data API."""

from __future__ import annotations

import datetime
import logging
from dataclasses import dataclass

import httpx
from sqlalchemy.orm import Session

from scout.db.models import WhaleTradeRow
from scout.retry import with_retry

logger = logging.getLogger("scout.analysis.whale")

_DATA_API_BASE = "https://data-api.polymarket.com"
_TRADES_PATH = "/trades"


@dataclass
class WhaleSignal:
    """Directional signal derived from whale trade activity."""

    condition_id: str
    yes_whale_count: int
    no_whale_count: int
    aligned: bool
    direction: str | None  # "YES", "NO", or None
    total_volume_usd: float


class WhaleTracker:
    """Fetch, aggregate, and persist whale trades for a given market.

    Usage::

        async with httpx.AsyncClient() as client:
            tracker = WhaleTracker(http=client)
            signal = await tracker.get_signal(condition_id)
    """

    def __init__(
        self,
        http: httpx.AsyncClient | None = None,
        min_whale_count: int = 2,
        lookback_hours: int = 24,
    ) -> None:
        self._min_whale_count = min_whale_count
        self._lookback_hours = lookback_hours
        self._owns_client = http is None
        self._http = http or httpx.AsyncClient(
            base_url=_DATA_API_BASE,
            timeout=30.0,
        )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @with_retry()
    async def fetch_whale_trades(
        self,
        condition_id: str,
        min_trade_usd: float = 5_000.0,
    ) -> list[dict]:
        """GET /trades for *condition_id*, filter by size and recency.

        Args:
            condition_id: Polymarket condition ID for the market.
            min_trade_usd: Minimum trade size in USD (passed to API as
                ``filterAmount``). Default lowered to $5,000 (from $10,000)
                to capture more real whale activity — community baseline is
                $500-$1K, $5K is a reasonable middle ground.

        Returns:
            List of raw trade dicts from the Data API, filtered to those
            within the lookback window.
        """
        params = {
            "market": condition_id,
            "filterType": "CASH",
            "filterAmount": int(min_trade_usd),
            "limit": 100,
        }
        resp = await self._http.get(_TRADES_PATH, params=params)
        resp.raise_for_status()
        trades: list[dict] = resp.json()

        # Root cause of zero whale data (Phase 12): API returns timestamp in
        # seconds, not milliseconds. The original code multiplied cutoff by
        # 1000, making every trade appear "too old" (1.77e9 < 1.77e12 always
        # false), silently dropping ALL trades. Fixed: cutoff stays in seconds.
        cutoff_s = (
            datetime.datetime.now(datetime.UTC)
            - datetime.timedelta(hours=self._lookback_hours)
        ).timestamp()

        recent = [
            t for t in trades if float(t.get("timestamp", 0)) >= cutoff_s
        ]
        logger.debug(
            "Fetched %d trades for %s, %d within %dh window",
            len(trades),
            condition_id,
            len(recent),
            self._lookback_hours,
        )
        return recent

    def aggregate_whale_signal(
        self,
        condition_id: str,
        trades: list[dict],
    ) -> WhaleSignal:
        """Aggregate raw trades into a directional whale signal.

        Groups by (proxyWallet, side) to count *unique* wallets per
        direction.  BUY side maps to YES, SELL side maps to NO.

        Args:
            condition_id: Market condition ID (included in result).
            trades: Raw trade dicts from the Data API.

        Returns:
            WhaleSignal with alignment status and directional counts.
        """
        yes_wallets: set[str] = set()
        no_wallets: set[str] = set()
        total_volume = 0.0

        for trade in trades:
            wallet = trade.get("proxyWallet", "")
            side = trade.get("side", "").upper()
            try:
                size_usd = float(trade.get("size", 0))
            except (ValueError, TypeError):
                size_usd = 0.0

            if side == "BUY":
                yes_wallets.add(wallet)
            elif side == "SELL":
                no_wallets.add(wallet)

            total_volume += size_usd

        yes_count = len(yes_wallets)
        no_count = len(no_wallets)

        # Aligned when the leading side has >= min_whale_count unique wallets.
        aligned = yes_count >= self._min_whale_count or no_count >= self._min_whale_count

        if aligned:
            direction: str | None = "YES" if yes_count >= no_count else "NO"
        else:
            direction = None

        return WhaleSignal(
            condition_id=condition_id,
            yes_whale_count=yes_count,
            no_whale_count=no_count,
            aligned=aligned,
            direction=direction,
            total_volume_usd=total_volume,
        )

    def persist_whale_trades(
        self,
        trades: list[dict],
        session: Session,
        condition_id: str,
    ) -> None:
        """Persist raw whale trades to the DB via *session*.

        The caller is responsible for committing the session.

        Args:
            trades: Raw trade dicts from the Data API.
            session: Active SQLAlchemy session.
            condition_id: Market condition ID for the FK column.
        """
        for trade in trades:
            side = trade.get("side", "").upper()
            mapped_side = "YES" if side == "BUY" else "NO"
            try:
                size_usd = float(trade.get("size", 0))
            except (ValueError, TypeError):
                size_usd = 0.0
            try:
                price = float(trade.get("price", 0))
            except (ValueError, TypeError):
                price = 0.0

            row = WhaleTradeRow(
                condition_id=condition_id,
                token_id=trade.get("asset", ""),  # Phase 12 fix: API uses "asset", not "asset_id"
                side=mapped_side,
                size_usd=size_usd,
                price=price,
            )
            session.add(row)

    async def get_signal(
        self,
        condition_id: str,
        session: Session | None = None,
    ) -> WhaleSignal:
        """Convenience: fetch trades, aggregate signal, optionally persist.

        Args:
            condition_id: Market condition ID.
            session: If provided, raw trades are persisted (caller commits).

        Returns:
            WhaleSignal for the market.
        """
        trades = await self.fetch_whale_trades(condition_id)
        signal = self.aggregate_whale_signal(condition_id, trades)

        if session is not None:
            self.persist_whale_trades(trades, session, condition_id=condition_id)

        return signal

    async def close(self) -> None:
        """Close the underlying HTTP client if it was self-created."""
        if self._owns_client:
            await self._http.aclose()
