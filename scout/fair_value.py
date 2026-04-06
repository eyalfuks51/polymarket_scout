"""Fair value computation engine for Polymarket v2.0 pipeline.

Combines empirical base rates from calibration data with bounded LLM context
adjustments to produce calibrated fair values, edge calculations, and confidence notes.

Formula:
    fair_value = clamp(base_rate + clamp(llm_adjustment, -0.10, +0.10), 0.05, 0.95)
    edge = fair_value - market_price
    edge_sufficient = abs(edge) >= 0.03

Requirements: CAL-03 (LLM adjustment clamping), CAL-04 (edge calculation),
              CAL-05 (base rate with confidence note and fallback)

Usage:
    py -m scout.fair_value <condition_id_or_url>
"""

from __future__ import annotations

import sys
from dataclasses import dataclass

from scout.base_rates import _MIN_CATEGORY_BUCKET_SAMPLE, get_base_rate

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_LLM_ADJ_MAX = 0.10   # Maximum LLM adjustment magnitude (±10pp)
_FV_MIN = 0.05        # Minimum fair value after clamping
_FV_MAX = 0.95        # Maximum fair value after clamping
_EDGE_THRESHOLD = 0.03  # Minimum edge magnitude for trade signal (3pp)


# ---------------------------------------------------------------------------
# FairValueResult dataclass
# ---------------------------------------------------------------------------

@dataclass
class FairValueResult:
    """Result of fair value computation.

    Fields:
        fair_value: Calibrated probability estimate, clamped to [0.05, 0.95].
        base_rate: Historical resolution rate from calibration DB (or market_price fallback).
        llm_adjustment: Clamped LLM context adjustment applied (0.0 if None provided).
        edge: fair_value - market_price (positive = market underpriced YES).
        edge_sufficient: True if abs(edge) >= 0.03 (3pp minimum threshold).
        confidence_note: Human-readable note on data quality and sample size.
    """

    fair_value: float
    base_rate: float
    llm_adjustment: float
    edge: float
    edge_sufficient: bool
    confidence_note: str


# ---------------------------------------------------------------------------
# Core computation
# ---------------------------------------------------------------------------

def compute_fair_value(
    market_price: float,
    llm_adjustment: float | None = None,
    db_path: str | None = None,
    conn=None,  # sqlite3.Connection | None
    horizon: int | None = None,
    market_question: str | None = None,
    category: str | None = None,
) -> FairValueResult:
    """Compute fair value for a market.

    Args:
        market_price: YES token CLOB midpoint price (0.0-1.0 scale).
        llm_adjustment: LLM context adjustment (-1.0 to 1.0 scale, clamped to ±0.10).
            Pass None if no context report is available yet (treated as 0.0).
        db_path: Path to calibration SQLite DB. Defaults to data/calibration.db.
        conn: Optional pre-opened sqlite3.Connection (used in tests / batch mode).
        horizon: Calibration horizon in days (7, 14, 30, or 60). When None (default),
            uses last_traded_price for full backwards compatibility. When specified,
            uses prices captured at that many days before market resolution.
        market_question: Market question text for subcategory classification.
            When bucket-level calibration data is insufficient, enables fallback
            to subcategory-specific base rate (e.g., elections ~20% vs overall ~27%).
        category: Optional category slug (e.g. 'electoral-politics'). When provided,
            get_base_rate uses category-specific calibration with automatic fallback
            to global rates when the category bucket has < 20 samples.

    Returns:
        FairValueResult with fair_value, base_rate, llm_adjustment, edge,
        edge_sufficient, and confidence_note.
    """
    # --- Step 1: Look up base rate from calibration DB ---
    yes_rate, sample_count, source = get_base_rate(
        market_price, db_path=db_path, conn=conn, horizon=horizon,
        market_question=market_question, category=category,
    )

    bucket_lower = int(market_price * 100) // 10 * 10
    bucket_label = f"{bucket_lower}-{bucket_lower + 10}%"
    horizon_note = f" at {horizon} days before resolution" if horizon is not None else ""

    if yes_rate is None:
        # Fallback: use market_price as base_rate, set warning note
        base_rate = market_price
        confidence_note = (
            f"No historical data available for {bucket_label} bucket{horizon_note} "
            f"(market_price={market_price:.1%} used as fallback base rate). "
            "Warning: calibration data absent — estimate unreliable."
        )
    elif source == "bucket":
        base_rate = yes_rate
        confidence_note = (
            f"Base rate from {sample_count} historical markets in {bucket_label} bucket"
            f"{horizon_note} (yes_rate={yes_rate:.1%})."
        )
    elif source == "global_fallback":
        base_rate = yes_rate
        confidence_note = (
            f"Global fallback: category '{category}' has fewer than {_MIN_CATEGORY_BUCKET_SAMPLE} "
            f"samples in {bucket_label} bucket{horizon_note}. "
            f"Using global bucket rate from {sample_count} markets "
            f"(yes_rate={yes_rate:.1%})."
        )
    elif source == "subcategory":
        from scout.base_rates import classify_subcategory
        subcat = classify_subcategory(market_question or "")
        base_rate = yes_rate
        confidence_note = (
            f"Category base rate from {sample_count} '{subcat}' markets "
            f"(yes_rate={yes_rate:.1%}). Bucket {bucket_label}{horizon_note} "
            f"has insufficient data — using subcategory fallback."
        )
    else:  # source == "category"
        base_rate = yes_rate
        confidence_note = (
            f"Overall politics base rate from {sample_count} markets "
            f"(yes_rate={yes_rate:.1%}). Bucket {bucket_label}{horizon_note} "
            f"has insufficient data — using category-wide fallback."
        )

    # --- Step 2: Clamp LLM adjustment to ±10pp ---
    raw_adjustment = llm_adjustment if llm_adjustment is not None else 0.0
    clamped_adjustment = max(-_LLM_ADJ_MAX, min(_LLM_ADJ_MAX, raw_adjustment))

    # --- Step 3: Compute fair value and clamp to [0.05, 0.95] ---
    raw_fair_value = base_rate + clamped_adjustment
    fair_value = max(_FV_MIN, min(_FV_MAX, raw_fair_value))

    # --- Step 4: Compute edge ---
    edge = fair_value - market_price
    edge_sufficient = abs(edge) >= _EDGE_THRESHOLD

    return FairValueResult(
        fair_value=fair_value,
        base_rate=base_rate,
        llm_adjustment=clamped_adjustment,
        edge=edge,
        edge_sufficient=edge_sufficient,
        confidence_note=confidence_note,
    )


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def _run_cli(condition_id: str) -> None:
    """Fetch market data, compute fair value, display Rich panel."""
    try:
        from rich.console import Console
        from rich.panel import Panel
        from rich.text import Text

        from scout.market_data import fetch_market_data
    except ImportError as e:
        print(f"Import error: {e}")
        sys.exit(1)

    console = Console()

    console.print(f"[dim]Fetching market data for: {condition_id}[/dim]")
    try:
        import asyncio
        market = asyncio.run(fetch_market_data(condition_id))
    except Exception as exc:  # noqa: BLE001
        console.print(f"[red]Failed to fetch market data: {exc}[/red]")
        sys.exit(1)

    result = compute_fair_value(market.market_price)

    # Format edge display
    edge_pct = result.edge * 100
    edge_sign = "+" if edge_pct >= 0 else ""
    edge_str = f"{edge_sign}{edge_pct:.1f} pp"

    edge_color = "green" if result.edge_sufficient else "yellow"
    edge_ok_str = "[green]YES[/green]" if result.edge_sufficient else "[red]NO[/red]"

    if result.llm_adjustment == 0.0:
        adj_str = "N/A (run context_engine first)"
    else:
        adj_str = f"{result.llm_adjustment:+.1%}"

    content = Text.assemble(
        ("Market:         ", "bold"),
        (market.question + "\n", ""),
        ("Market Price:   ", "bold"),
        (f"{market.market_price:.1%}\n", "cyan"),
        ("Base Rate:      ", "bold"),
        (f"{result.base_rate:.1%}\n", "cyan"),
        ("LLM Adjustment: ", "bold"),
        (f"{adj_str}\n", "dim"),
        ("Fair Value:     ", "bold"),
        (f"{result.fair_value:.1%}\n", "green"),
        ("Edge:           ", "bold"),
        (f"{edge_str}\n", edge_color),
        ("Edge Sufficient:", "bold"),
        (" "),
    )
    console.print(
        Panel(content, title="[bold]Fair Value Analysis[/bold]", border_style="blue")
    )
    console.print(edge_ok_str)
    console.print(f"[dim]{result.confidence_note}[/dim]")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Compute fair value for a Polymarket market."
    )
    parser.add_argument(
        "condition_id",
        nargs="?",
        help="Polymarket condition_id or URL",
    )
    args = parser.parse_args()

    if not args.condition_id:
        parser.print_help()
        sys.exit(0)

    _run_cli(args.condition_id)
