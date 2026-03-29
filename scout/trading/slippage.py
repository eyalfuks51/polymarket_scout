"""Slippage model for paper trade execution.

Models price impact based on trade size relative to market liquidity.
Slippage range: [0.01, 0.03] in price units (1–3 cents).
"""

from __future__ import annotations

_SLIPPAGE_FLOOR = 0.01
_SLIPPAGE_CEILING = 0.03
_PRICE_FLOOR = 0.01
_PRICE_CEILING = 0.99


def estimate_slippage(size_usd: float, liquidity: float) -> float:
    """Estimate price slippage for a trade.

    Formula: 0.01 + 0.02 * (size_usd / liquidity), clamped to [0.01, 0.03].

    Args:
        size_usd: Trade size in USD.
        liquidity: Market liquidity in USD.

    Returns:
        Slippage amount in price units (e.g. 0.015 means 1.5 cents).
    """
    if liquidity <= 0:
        return _SLIPPAGE_CEILING

    raw = 0.01 + 0.02 * (size_usd / liquidity)
    return float(max(_SLIPPAGE_FLOOR, min(_SLIPPAGE_CEILING, raw)))


def apply_slippage(market_price: float, side: str, slippage: float) -> float:
    """Apply slippage to a market price to get entry price.

    Buying always results in a worse fill — entry price = market_price + slippage.
    This holds for both YES and NO sides (both are purchases at a price).

    Args:
        market_price: Current market price (0.0–1.0).
        side: Trade side — "YES" or "NO".
        slippage: Slippage amount from estimate_slippage.

    Returns:
        Entry price after slippage, clamped to [0.01, 0.99].
    """
    entry_price = market_price + slippage
    return float(max(_PRICE_FLOOR, min(_PRICE_CEILING, entry_price)))
