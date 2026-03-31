"""Historical base rates module for politics/geopolitics markets.

Fetches resolved markets from the Polymarket Gamma API, stores them in a
local SQLite database (idempotent), and computes calibration tables showing
how often markets at each 10pp price bucket actually resolved YES.

Usage:
    py -m scout.base_rates collect   # fetch and store resolved markets
    py -m scout.base_rates show      # display calibration table
"""

from __future__ import annotations

import asyncio
import logging
import os
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone

import click
import httpx
from rich.console import Console
from rich.table import Table

from scout.models import Market

logger = logging.getLogger("scout.base_rates")
console = Console()

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_GAMMA_BASE_URL = "https://gamma-api.polymarket.com"
_DEFAULT_DB_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "calibration.db")

POLITICS_CATEGORIES = frozenset(
    ["politics", "geopolitics", "us politics", "political", "global politics"]
)

# Bucket boundaries: 10, 20, ..., 80 — each bucket is [lower, upper)
_BUCKET_LOWERS = [10, 20, 30, 40, 50, 60, 70, 80]


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------

@dataclass
class ResolvedMarket:
    """A resolved Polymarket market used for base-rate calibration."""

    condition_id: str
    question: str
    final_resolution: str  # "YES" or "NO"
    last_traded_price: float  # price of YES token at close (0.0-1.0)
    category: str
    end_date: str  # ISO format string
    collected_at: str  # ISO format string


@dataclass
class BaseBucket:
    """A 10pp price bucket for the calibration table."""

    lower: int   # e.g. 60
    upper: int   # e.g. 70
    label: str   # e.g. "60-70%"
    count: int   # total resolved markets in bucket
    yes_count: int  # markets that resolved YES
    yes_rate: float | None  # yes_count / count, or None if count == 0


# ---------------------------------------------------------------------------
# SQLite helpers
# ---------------------------------------------------------------------------

def _get_db(db_path: str | None = None) -> sqlite3.Connection:
    """Return a SQLite connection with WAL mode and the resolved_markets table.

    Creates the database and table if they don't exist yet.
    The ``data/`` directory is created automatically.
    """
    if db_path is None:
        db_path = _DEFAULT_DB_PATH

    # Ensure data directory exists
    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)

    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS resolved_markets (
            condition_id TEXT PRIMARY KEY,
            question TEXT NOT NULL,
            final_resolution TEXT NOT NULL,
            last_traded_price REAL NOT NULL,
            category TEXT NOT NULL,
            end_date TEXT,
            collected_at TEXT NOT NULL
        )
        """
    )
    conn.commit()
    return conn


# ---------------------------------------------------------------------------
# Gamma API fetching
# ---------------------------------------------------------------------------

async def _fetch_resolved_page(
    http: httpx.AsyncClient,
    offset: int,
    limit: int = 100,
) -> list[Market]:
    """Fetch one page of resolved (closed) markets from the Gamma API.

    Uses ``closed=true`` to retrieve resolved markets. Falls back to
    ``active=false`` if needed but ``closed=true`` is the standard param.
    """
    response = await http.get(
        f"{_GAMMA_BASE_URL}/markets",
        params={"closed": "true", "limit": str(limit), "offset": str(offset)},
    )
    response.raise_for_status()
    raw = response.json()

    markets: list[Market] = []
    if not isinstance(raw, list):
        return markets

    for item in raw:
        if not isinstance(item, dict):
            continue
        # Inject winning_outcome from winnerOutcome (Gamma API field name)
        winner = item.get("winnerOutcome") or item.get("winning_outcome") or item.get("winner")
        if winner is not None:
            item["winning_outcome"] = winner
        try:
            market = Market.model_validate(item)
            markets.append(market)
        except Exception:  # noqa: BLE001
            logger.debug("Skipping malformed market item: %s", item.get("conditionId"))

    return markets


def _extract_yes_price(market: Market) -> float:
    """Return the YES token price for a market."""
    for token in market.tokens:
        if token.outcome.strip().lower() in ("yes",):
            return token.price
    # Fallback: first token is YES by convention in binary markets
    if market.tokens:
        return market.tokens[0].price
    return 0.5


def _map_resolution(market: Market) -> str | None:
    """Map the market's winning_outcome to 'YES' or 'NO'. Returns None if unknown."""
    if not market.winning_outcome:
        return None
    outcome = market.winning_outcome.strip().lower()
    if outcome in ("yes", "true", "1"):
        return "YES"
    if outcome in ("no", "false", "0"):
        return "NO"
    return None


# ---------------------------------------------------------------------------
# Collection
# ---------------------------------------------------------------------------

async def collect_resolved_markets(
    db_path: str | None = None,
    max_pages: int = 50,
    conn: sqlite3.Connection | None = None,
) -> int:
    """Fetch resolved politics/geopolitics markets from Gamma API and store them.

    Idempotent — duplicate condition_ids are silently skipped via INSERT OR IGNORE.

    Args:
        db_path: Path to the calibration SQLite database. Defaults to data/calibration.db.
        max_pages: Maximum number of API pages to fetch (100 markets/page).
        conn: Optional pre-opened SQLite connection (used in tests).

    Returns:
        Number of newly inserted rows.
    """
    close_conn = conn is None
    if conn is None:
        conn = _get_db(db_path=db_path)

    inserted = 0
    limit = 100
    now = datetime.now(timezone.utc).isoformat()

    async with httpx.AsyncClient(timeout=30.0) as http:
        for page in range(max_pages):
            offset = page * limit
            markets = await _fetch_resolved_page(http, offset=offset, limit=limit)

            if not markets:
                logger.info("No more markets at offset %d — stopping.", offset)
                break

            if page % 5 == 0 and page > 0:
                logger.info("Fetched page %d (%d markets)...", page, len(markets))

            for market in markets:
                # Filter by category
                if not market.category:
                    continue
                if market.category.strip().lower() not in POLITICS_CATEGORIES:
                    continue

                # Must have a resolved winning outcome
                resolution = _map_resolution(market)
                if resolution is None:
                    continue

                yes_price = _extract_yes_price(market)
                end_date_str = (
                    market.end_date.isoformat() if market.end_date else None
                )

                try:
                    cursor = conn.execute(
                        """
                        INSERT OR IGNORE INTO resolved_markets
                        (condition_id, question, final_resolution, last_traded_price,
                         category, end_date, collected_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            market.condition_id,
                            market.question,
                            resolution,
                            yes_price,
                            market.category,
                            end_date_str,
                            now,
                        ),
                    )
                    inserted += cursor.rowcount
                except sqlite3.IntegrityError:
                    pass  # Already exists — idempotent

            conn.commit()

    if close_conn:
        conn.close()

    logger.info("Inserted %d new resolved markets.", inserted)
    return inserted


# ---------------------------------------------------------------------------
# Calibration table computation
# ---------------------------------------------------------------------------

def compute_base_rate_table(
    db_path: str | None = None,
    conn: sqlite3.Connection | None = None,
) -> list[BaseBucket]:
    """Compute the calibration table from stored resolved markets.

    Returns 8 BaseBucket objects (10-20% through 80-90%), each showing the
    YES resolution rate for markets whose last_traded_price fell in that bucket.

    Markets with last_traded_price < 0.10 or >= 0.90 are excluded.

    Args:
        db_path: Path to calibration DB. Defaults to data/calibration.db.
        conn: Optional pre-opened SQLite connection (used in tests).

    Returns:
        List of 8 BaseBucket objects sorted by lower bound.
    """
    close_conn = conn is None
    if conn is None:
        conn = _get_db(db_path=db_path)

    rows = conn.execute(
        "SELECT last_traded_price, final_resolution FROM resolved_markets"
    ).fetchall()

    if close_conn:
        conn.close()

    # Build bucket accumulators: {lower: [total, yes_count]}
    buckets: dict[int, list[int]] = {lower: [0, 0] for lower in _BUCKET_LOWERS}

    for price, resolution in rows:
        if price < 0.10 or price >= 0.90:
            continue
        # Map price to bucket lower: floor to nearest 10pp
        bucket_lower = int(price * 100) // 10 * 10
        # Clamp to valid range (10-80)
        if bucket_lower < 10:
            bucket_lower = 10
        if bucket_lower > 80:
            bucket_lower = 80
        if bucket_lower not in buckets:
            continue
        buckets[bucket_lower][0] += 1
        if resolution == "YES":
            buckets[bucket_lower][1] += 1

    result: list[BaseBucket] = []
    for lower in _BUCKET_LOWERS:
        upper = lower + 10
        total, yes_count = buckets[lower]
        yes_rate = yes_count / total if total > 0 else None
        result.append(
            BaseBucket(
                lower=lower,
                upper=upper,
                label=f"{lower}-{upper}%",
                count=total,
                yes_count=yes_count,
                yes_rate=yes_rate,
            )
        )

    return result


def get_base_rate(
    price: float,
    db_path: str | None = None,
    conn: sqlite3.Connection | None = None,
) -> tuple[float | None, int]:
    """Look up the empirical YES resolution rate for a market at the given price.

    Args:
        price: The YES token price (0.0-1.0 scale).
        db_path: Path to calibration DB. Defaults to data/calibration.db.
        conn: Optional pre-opened SQLite connection (used in tests).

    Returns:
        (yes_rate, sample_count) — yes_rate is None if insufficient data or
        price is outside the 10-90% range.
    """
    if price < 0.10 or price >= 0.90:
        return (None, 0)

    buckets = compute_base_rate_table(db_path=db_path, conn=conn)
    bucket_lower = int(price * 100) // 10 * 10

    for bucket in buckets:
        if bucket.lower == bucket_lower:
            return (bucket.yes_rate, bucket.count)

    return (None, 0)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

@click.group()
def base_rates_cli() -> None:
    """Historical base rates for politics/geopolitics markets."""


@base_rates_cli.command("collect")
@click.option("--max-pages", default=50, help="Maximum API pages to fetch (100 markets/page).")
def collect_cmd(max_pages: int) -> None:
    """Fetch resolved markets and store in calibration DB."""
    console.print("[bold]Fetching resolved politics/geopolitics markets...[/bold]")
    count = asyncio.run(collect_resolved_markets(max_pages=max_pages))
    console.print(f"[green]Collected {count} new resolved markets[/green]")


@base_rates_cli.command("show")
def show_cmd() -> None:
    """Display calibration table with historical resolution rates."""
    buckets = compute_base_rate_table()

    total = sum(b.count for b in buckets)
    if total == 0:
        console.print(
            "[yellow]No data yet. Run `py -m scout.base_rates collect` first.[/yellow]"
        )
        return

    table = Table(
        title="Historical Base Rates (Politics/Geopolitics)",
        show_header=True,
        header_style="bold",
    )
    table.add_column("Bucket", style="cyan", width=10)
    table.add_column("Markets", justify="right", width=9)
    table.add_column("YES Rate", justify="right", width=10)

    for bucket in buckets:
        if bucket.yes_rate is None:
            rate_str = "N/A"
            style = ""
        else:
            rate_str = f"{bucket.yes_rate:.1%}"
            style = "green" if bucket.count > 5 else ""

        table.add_row(
            bucket.label,
            str(bucket.count),
            rate_str,
            style=style,
        )

    console.print(table)
    console.print(f"\nTotal resolved markets: {total}")


if __name__ == "__main__":
    base_rates_cli()
