"""Edge calculation: AI probability vs market price minus taker fee."""

from __future__ import annotations

TAKER_FEE = 0.002
"""Conservative taker fee (0.2%) applied to all edge calculations."""


def calculate_edge(ai_probability_pct: int, market_price: float) -> float:
    """Calculate the edge as AI probability minus market price minus taker fee.

    Args:
        ai_probability_pct: AI-estimated probability (0-100 integer).
        market_price: Current market price for the outcome (0.0-1.0).

    Returns:
        Edge as a float. Positive means favorable, negative means unfavorable.
    """
    ai_prob = ai_probability_pct / 100.0
    return ai_prob - market_price - TAKER_FEE
