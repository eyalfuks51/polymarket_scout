"""Historical base rates module for politics/geopolitics markets.

Fetches resolved markets from the Polymarket Gamma API (via the /events endpoint),
stores them in a local SQLite database (idempotent), and computes calibration tables
showing how often markets at each 10pp price bucket actually resolved YES.

API notes:
- Uses /events endpoint with closed=true and tag filtering (tags contain "Politics" or
  "global politics"), as the /markets endpoint does not expose category for closed markets.
- Resolution is determined from outcomePrices: YES price >= 0.99 = YES, <= 0.01 = NO.
- lastTradePrice (not outcomePrices) is stored as the pre-settlement price for calibration.
  Markets with lastTradePrice == 0 are skipped (pre-CLOB era, no reliable price data).

Usage:
    py -m scout.base_rates collect   # fetch and store resolved markets
    py -m scout.base_rates show      # display calibration table
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime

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

# Tag labels (case-insensitive) that identify politics/geopolitics events
POLITICS_TAGS = frozenset(
    ["politics", "global politics", "geopolitics", "us politics", "political"]
)

# Legacy: category values used by older events that have a category field
POLITICS_CATEGORIES = frozenset(
    [
        "politics", "geopolitics", "us politics", "political", "global politics",
        "us-current-affairs", "ukraine & russia",
    ]
)

# Price threshold to detect settlement (YES settled at 1.0 or 0.0)
_SETTLED_THRESHOLD = 0.99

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
    last_traded_price: float  # YES token price before settlement (0.0-1.0)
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
# Gamma API fetching (events-based)
# ---------------------------------------------------------------------------

def _is_politics_event(event: dict) -> bool:
    """Return True if the event is tagged as politics/geopolitics."""
    # Check tags list (newer Polymarket API format)
    tags = event.get("tags", []) or []
    for tag in tags:
        label = (tag.get("label", "") or tag.get("slug", "") or "").strip().lower()
        if label in POLITICS_TAGS:
            return True
    # Fallback: check category field (older API format)
    category = (event.get("category", "") or "").strip().lower()
    if category in POLITICS_CATEGORIES:
        return True
    return False


def _parse_outcome_prices(raw: str | list) -> list[float]:
    """Parse outcomePrices from Gamma API (may be JSON string or list)."""
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return []
    if not isinstance(raw, list):
        return []
    result = []
    for p in raw:
        try:
            result.append(float(p))
        except (ValueError, TypeError):
            result.append(0.0)
    return result


def _determine_resolution(outcome_prices: list[float]) -> str | None:
    """Return 'YES' or 'NO' based on settled outcomePrices, or None if unsettled."""
    if not outcome_prices:
        return None
    yes_price = outcome_prices[0]
    if yes_price >= _SETTLED_THRESHOLD:
        return "YES"
    if yes_price <= (1 - _SETTLED_THRESHOLD):
        return "NO"
    return None  # Not conclusively settled


async def _fetch_resolved_page(
    http: httpx.AsyncClient,
    offset: int,
    limit: int = 100,
) -> list[Market] | None:
    """Fetch one page of resolved politics/geopolitics markets via the events endpoint.

    Fetches events with closed=true, extracts markets from each event,
    and filters to politics/geopolitics tags. Returns Market objects with
    winning_outcome set based on outcomePrices analysis.

    Returns:
        list[Market]: Filtered politics markets from this page (may be empty list
            if the page has events but none are politics/resolved).
        None: The raw events page was empty — end of pagination reached.
    """
    response = await http.get(
        f"{_GAMMA_BASE_URL}/events",
        params={"closed": "true", "limit": str(limit), "offset": str(offset)},
    )
    response.raise_for_status()
    raw = response.json()

    if not isinstance(raw, list) or len(raw) == 0:
        return None  # Signal end-of-pagination to caller

    markets: list[Market] = []

    for event in raw:
        if not isinstance(event, dict):
            continue
        if not _is_politics_event(event):
            continue

        category = (event.get("category", "") or "politics").strip()
        event_markets = event.get("markets", []) or []

        for mraw in event_markets:
            if not isinstance(mraw, dict):
                continue

            # Determine resolution from outcomePrices (settlement prices near 0 or 1)
            prices_raw = mraw.get("outcomePrices", "[]")
            prices = _parse_outcome_prices(prices_raw)
            resolution = _determine_resolution(prices)
            if resolution is None:
                continue  # Not clearly resolved

            # Skip markets with no lastTradePrice (pre-CLOB era, no reliable price data)
            last_trade = mraw.get("lastTradePrice") or 0
            try:
                last_trade = float(last_trade)
            except (ValueError, TypeError):
                last_trade = 0.0
            if last_trade == 0.0:
                continue

            # Inject fields for Market model compatibility
            mraw_copy = dict(mraw)
            mraw_copy["winning_outcome"] = resolution
            mraw_copy["category"] = category
            # Override outcomePrices with lastTradePrice for the YES token so that
            # Market.tokens[0].price reflects the pre-settlement price, not 0/1.
            no_price = round(1.0 - last_trade, 6)
            mraw_copy["outcomePrices"] = json.dumps([str(last_trade), str(no_price)])

            try:
                market = Market.model_validate(mraw_copy)
                markets.append(market)
            except Exception:  # noqa: BLE001
                logger.debug(
                    "Skipping malformed market item: %s", mraw.get("conditionId")
                )

    return markets


def _extract_yes_price_from_last_trade(market: Market) -> float:
    """Extract YES token's last traded price from Market.

    The Market model stores winning_outcome and tokens but not lastTradePrice.
    We use the YES token price from the tokens list as the pre-settlement price.
    For binary markets, first token is YES.
    """
    for token in market.tokens:
        if token.outcome.strip().lower() == "yes":
            return token.price
    if market.tokens:
        return market.tokens[0].price
    return 0.5


def _map_resolution(market: Market) -> str | None:
    """Map the market's winning_outcome to 'YES' or 'NO'. Returns None if unknown."""
    if not market.winning_outcome:
        return None
    outcome = market.winning_outcome.strip().upper()
    if outcome in ("YES", "TRUE", "1"):
        return "YES"
    if outcome in ("NO", "FALSE", "0"):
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

    Uses the /events endpoint with politics tag filtering. Idempotent — duplicate
    condition_ids are silently skipped via INSERT OR IGNORE.

    Args:
        db_path: Path to the calibration SQLite database. Defaults to data/calibration.db.
        max_pages: Maximum number of API pages to fetch (100 events/page).
        conn: Optional pre-opened SQLite connection (used in tests).

    Returns:
        Number of newly inserted rows.
    """
    close_conn = conn is None
    if conn is None:
        conn = _get_db(db_path=db_path)

    inserted = 0
    limit = 100
    now = datetime.now(UTC).isoformat()

    async with httpx.AsyncClient(timeout=30.0) as http:
        for page in range(max_pages):
            offset = page * limit
            page_result = await _fetch_resolved_page(http, offset=offset, limit=limit)

            if page % 5 == 0 and page > 0:
                logger.info("Fetched page %d...", page)

            # None = raw events page was empty => end of pagination
            if page_result is None:
                logger.info("No more events at offset %d — stopping.", offset)
                break

            markets = page_result

            for market in markets:
                resolution = _map_resolution(market)
                if resolution is None:
                    continue

                yes_price = _extract_yes_price_from_last_trade(market)
                end_date_str = (
                    market.end_date.isoformat() if market.end_date else None
                )
                category = market.category or "politics"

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
                            category,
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
@click.option("--max-pages", default=50, help="Maximum API pages to fetch (100 events/page).")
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
