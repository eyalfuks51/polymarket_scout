"""Composite score calculator combining edge, confidence, and whale alignment."""

from __future__ import annotations

from dataclasses import dataclass

from scout.analysis.whale import WhaleSignal

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

DEFAULT_WEIGHTS: dict[str, float] = {
    "edge": 0.5,
    "confidence": 0.3,
    "whale": 0.2,
}

CONFIDENCE_MAP: dict[str, float] = {
    "HIGH": 1.0,
    "MEDIUM": 0.6,
    "LOW": 0.0,
}

_EDGE_NORMALIZATION_DIVISOR = 0.20  # 20% edge = full score


# ---------------------------------------------------------------------------
# Dataclass
# ---------------------------------------------------------------------------


@dataclass
class CompositeScore:
    """Individual components and weighted total of the composite ranking score."""

    edge_component: float
    confidence_component: float
    whale_component: float
    total: float


# ---------------------------------------------------------------------------
# Core function
# ---------------------------------------------------------------------------


def compute_composite_score(
    edge: float,
    confidence: str,
    whale_signal: WhaleSignal | None = None,
    recommended_side: str | None = None,
    weights: dict[str, float] | None = None,
) -> CompositeScore:
    """Compute a composite score from three independent signals.

    Args:
        edge: Absolute edge as a decimal fraction (e.g. 0.15 for 15%).
            Normalised so that 0.20 (20%) yields a component of 1.0; capped
            at 1.0 for larger values.
        confidence: Categorical confidence level — "HIGH", "MEDIUM", or "LOW".
            Mapped to 1.0, 0.6, and 0.0 respectively.
        whale_signal: Optional WhaleSignal from the whale tracker.  When
            *None*, the whale component is 0.0.
        recommended_side: The AI-recommended side ("YES" or "NO").  Used to
            determine whether whale alignment boosts or merely partially
            supports the score.
        weights: Optional weight overrides.  Keys must be "edge",
            "confidence", and "whale".  Defaults to DEFAULT_WEIGHTS.

    Returns:
        CompositeScore with per-component values and weighted total.
    """
    w = weights if weights is not None else DEFAULT_WEIGHTS

    # --- Edge component ---
    edge_component = min(edge / _EDGE_NORMALIZATION_DIVISOR, 1.0)

    # --- Confidence component ---
    confidence_component = CONFIDENCE_MAP.get(confidence.upper(), 0.0)

    # --- Whale component ---
    if whale_signal is None or not whale_signal.aligned:
        whale_component = 0.0
    elif recommended_side is not None and whale_signal.direction == recommended_side:
        whale_component = 1.0
    else:
        # Aligned but direction unknown or opposite — partial support
        whale_component = 0.5

    # --- Weighted total ---
    total = (
        edge_component * w["edge"]
        + confidence_component * w["confidence"]
        + whale_component * w["whale"]
    )

    return CompositeScore(
        edge_component=edge_component,
        confidence_component=confidence_component,
        whale_component=whale_component,
        total=total,
    )
