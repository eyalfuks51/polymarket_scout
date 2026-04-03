"""Rich display helpers for CLI output.

Provides formatted Rich Table and Panel builders for scan results
and daily run summaries.
"""

from __future__ import annotations

from rich.panel import Panel
from rich.table import Table
from rich.text import Text


def safe_text(text: str) -> str:
    """Replace non-ASCII chars that may crash Windows cp1252 console."""
    return text.encode("ascii", errors="replace").decode("ascii")


def build_scan_table(
    results: list[dict],
    scanned_count: int,
    filtered_count: int,
    recommended_ids: set[str] | None = None,
) -> Table:
    """Build a Rich Table for scan results.

    Shows ALL analyzed markets sorted by edge. Edge-positive markets are
    highlighted green, recommended markets are marked with a star.

    Args:
        results: List of analyzed market dicts with keys:
            question, yes_price, edge, ai_probability, confidence,
            volume_24h, liquidity, hours_to_expiry.
        scanned_count: Total markets scanned from Gamma API.
        filtered_count: Markets filtered out (did not pass thresholds).
        recommended_ids: Set of condition_ids that became recommendations.

    Returns:
        Rich Table ready to print.
    """
    recommended_ids = recommended_ids or set()
    table = Table(title="Scout Scan Results", show_header=True, header_style="bold")

    table.add_column("Question", max_width=45, no_wrap=False)
    table.add_column("AI Prob", justify="right")
    table.add_column("Price", justify="right")
    table.add_column("Edge", justify="right")
    table.add_column("Conf", justify="center")
    table.add_column("Side", justify="center")
    table.add_column("Vol 24h", justify="right")

    for rec in results:
        condition_id = rec.get("condition_id", "")
        is_rec = condition_id in recommended_ids
        question = safe_text(rec.get("question", ""))
        if len(question) > 45:
            question = question[:42] + "..."

        edge = rec.get("edge", 0.0)
        ai_prob = rec.get("ai_probability", 0)
        confidence = rec.get("confidence", "")
        side = rec.get("recommended_side", "")

        # Color coding: green for positive edge, red for negative, bold for recommendations
        if is_rec:
            edge_style = "bold green"
            q_style = "bold cyan"
        elif edge > 0:
            edge_style = "green"
            q_style = "cyan"
        else:
            edge_style = "red"
            q_style = "dim"

        marker = " *" if is_rec else ""

        table.add_row(
            Text(question + marker, style=q_style),
            f"{ai_prob}%",
            f"{rec.get('yes_price', 0.0):.2f}",
            Text(f"{edge:+.3f}", style=edge_style),
            confidence,
            side,
            f"${rec.get('volume_24h', 0.0):,.0f}",
        )

    rec_count = len(recommended_ids)
    table.caption = (
        f"{len(results)} analyzed | {rec_count} recommended | "
        f"{scanned_count} fetched | {filtered_count} filtered"
    )

    return table


def build_daily_summary(stats: dict) -> Panel:
    """Build a Rich Panel for the daily run summary.

    Args:
        stats: Dict with keys: scanned, filtered, recommendations, trades,
            positions_updated, resolved, balance, day_pnl, errors.

    Returns:
        Rich Panel ready to print.
    """
    text = Text()

    text.append("Markets scanned:      ", style="bold")
    text.append(f"{stats.get('scanned', 0)}\n")

    text.append("New recommendations:  ", style="bold")
    text.append(f"{stats.get('recommendations', 0)}\n")

    text.append("Trades executed:      ", style="bold")
    text.append(f"{stats.get('trades', 0)}\n")

    text.append("Positions updated:    ", style="bold")
    text.append(f"{stats.get('positions_updated', 0)}\n")

    text.append("Markets resolved:     ", style="bold")
    text.append(f"{stats.get('resolved', 0)}\n")

    text.append("Balance:              ", style="bold")
    balance = stats.get("balance", 0.0)
    text.append(f"${balance:.2f}\n")

    text.append("Day P&L:              ", style="bold")
    day_pnl = stats.get("day_pnl", 0.0)
    text.append(f"{day_pnl:+.2f}\n")

    error_count = stats.get("errors", 0)
    text.append("Errors:               ", style="bold")
    if error_count > 0:
        text.append(f"{error_count}", style="bold red")
    else:
        text.append(f"{error_count}")

    return Panel(text, title="Daily Run Summary", border_style="blue")
