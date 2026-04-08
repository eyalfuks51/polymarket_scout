"""Shared whale signal contract for the news pipeline.

Provides WhaleSignalResult dataclass and get_whale_signal_for_trade() async function.
Network failures are swallowed and return a zero-signal result so the news cycle
is never disrupted by whale API outages.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import httpx

from scout.analysis.whale import WhaleTracker

logger = logging.getLogger("scout.whale_signals")


@dataclass
class WhaleSignalResult:
    """Directional whale signal for a single market, ready for prompt injection.

    Fields:
        condition_id: Polymarket condition ID for the market.
        yes_whale_count: Unique whale wallets on the YES (BUY) side.
        no_whale_count: Unique whale wallets on the NO (SELL) side.
        direction: "YES", "NO", or None (None = no alignment).
        total_volume_usd: Total USD volume of whale trades in the lookback window.
        aligned: True when the leading side has >= min_whale_count unique wallets.
        lookback_hours: Hours used for this signal (default 24).
    """

    condition_id: str
    yes_whale_count: int
    no_whale_count: int
    direction: str | None       # "YES", "NO", or None
    total_volume_usd: float
    aligned: bool               # True when leading side >= min_whale_count
    lookback_hours: int         # hours used for this signal


def _zero_signal(condition_id: str, lookback_hours: int = 24) -> WhaleSignalResult:
    """Return a zero-signal result used when the API is unreachable."""
    return WhaleSignalResult(
        condition_id=condition_id,
        yes_whale_count=0,
        no_whale_count=0,
        direction=None,
        total_volume_usd=0.0,
        aligned=False,
        lookback_hours=lookback_hours,
    )


async def get_whale_signal_for_trade(
    condition_id: str,
    min_whale_count: int = 2,
    lookback_hours: int = 24,
) -> WhaleSignalResult:
    """Fetch and aggregate whale signal for a single market.

    Creates a WhaleTracker with its own AsyncClient (self-managed lifecycle),
    calls get_signal(), and maps the result to WhaleSignalResult.

    On any network error (httpx.HTTPError or broader Exception from the API
    layer), logs a warning and returns a zero-signal result so the caller
    (news daemon, CLI) is never disrupted by whale API outages.

    Args:
        condition_id: Polymarket condition ID for the market.
        min_whale_count: Minimum unique whale wallets on one side for alignment.
        lookback_hours: Lookback window in hours (default 24).

    Returns:
        WhaleSignalResult populated from the API, or a zero-signal fallback.
    """
    tracker = WhaleTracker(
        http=None,  # tracker owns its AsyncClient (_owns_client=True)
        min_whale_count=min_whale_count,
        lookback_hours=lookback_hours,
    )
    try:
        signal = await tracker.get_signal(condition_id)
        return WhaleSignalResult(
            condition_id=signal.condition_id,
            yes_whale_count=signal.yes_whale_count,
            no_whale_count=signal.no_whale_count,
            direction=signal.direction,
            total_volume_usd=signal.total_volume_usd,
            aligned=signal.aligned,
            lookback_hours=lookback_hours,
        )
    except httpx.HTTPError as exc:
        logger.warning(
            "Whale API HTTP error for %s: %s — returning zero-signal",
            condition_id,
            exc,
        )
        return _zero_signal(condition_id, lookback_hours)
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "Whale signal fetch failed for %s: %s — returning zero-signal",
            condition_id,
            exc,
        )
        return _zero_signal(condition_id, lookback_hours)
    finally:
        await tracker.close()
