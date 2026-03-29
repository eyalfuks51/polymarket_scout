"""Rich display helpers for CLI output.

Provides formatted Rich Table and Panel builders for scan results
and daily run summaries.
"""

from __future__ import annotations

from rich.panel import Panel
from rich.table import Table
from rich.text import Text


def build_scan_table(
    results: list[dict],
    scanned_count: int,
    filtered_count: int,
) -> Table:
    """Build a Rich Table for scan results.

    Args:
        results: List of recommendation/market dicts with keys:
            question, yes_price (or market_price), edge, volume_24h,
            liquidity, hours_to_expiry.
        scanned_count: Total markets scanned from Gamma API.
        filtered_count: Markets filtered out (did not pass thresholds).

    Returns:
        Rich Table ready to print.
    """
    table = Table(title="Scout Scan Results", show_header=True, header_style="bold")

    table.add_column("Question", style="cyan", max_width=50, no_wrap=False)
    table.add_column("YES Price", style="magenta", justify="right")
    table.add_column("Edge", style="green", justify="right")
    table.add_column("Volume 24h", justify="right")
    table.add_column("Liquidity", justify="right")
    table.add_column("Hrs to Expiry", justify="right")

    for rec in results:
        question = rec.get("question", "")
        # Truncate to 50 chars for readability
        if len(question) > 50:
            question = question[:47] + "..."

        yes_price = rec.get("yes_price", rec.get("market_price", 0.0))
        edge = rec.get("edge", 0.0)
        volume_24h = rec.get("volume_24h", 0.0)
        liquidity = rec.get("liquidity", 0.0)
        hours_to_expiry = rec.get("hours_to_expiry", 0.0)

        table.add_row(
            question,
            f"{yes_price:.3f}",
            f"{edge:+.3f}",
            f"${volume_24h:,.0f}",
            f"${liquidity:,.0f}",
            f"{hours_to_expiry:.1f}",
        )

    found_count = len(results)
    table.caption = (
        f"{found_count} markets found | {scanned_count} scanned | {filtered_count} filtered"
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
