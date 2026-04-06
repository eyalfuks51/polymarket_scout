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

Multi-horizon price data (price_at_7d, price_at_14d, price_at_30d, price_at_60d):
- The Polymarket CLOB API provides a /prices-history endpoint (no auth required) that
  accepts a token_id (clobTokenIds[0] from Gamma) and returns price time-series.
- When collecting resolved markets, we store the YES CLOB token ID and attempt to fetch
  prices at 7d, 14d, 30d, 60d before market resolution (end_date).
- For very old markets (pre-CLOB era, or markets where end_date - horizon < CLOB launch),
  price_at_Xd will be NULL.
- The market_snapshots table enables forward-looking collection: each weekly run stores
  current YES prices of open markets; when they resolve, horizon prices are computed from
  snapshots.

Usage:
    py -m scout.base_rates collect             # fetch and store resolved markets
    py -m scout.base_rates collect --backfill-prices  # also fetch horizon prices for existing rows
    py -m scout.base_rates show                # display calibration table (all horizons)
    py -m scout.base_rates show --horizon 14   # display 14d-horizon calibration table
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone

import click
import httpx
from rich.console import Console
from rich.table import Table

from scout.filters import POLITICS_CATEGORIES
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

# Price threshold to detect settlement (YES settled at 1.0 or 0.0)
_SETTLED_THRESHOLD = 0.99

# Bucket boundaries: 10, 20, ..., 80 — each bucket is [lower, upper)
_BUCKET_LOWERS = [10, 20, 30, 40, 50, 60, 70, 80]

# CLOB API base URL for price history (no auth required for read-only price queries)
_CLOB_BASE_URL = "https://clob.polymarket.com"

# Supported calibration horizons in days
_VALID_HORIZONS = frozenset([1, 7, 14, 30, 60])

# Minimum bucket sample size — below this, fall back to category base rate
_MIN_BUCKET_SAMPLE = 10

# Minimum category-filtered bucket sample size — below this, fall back to global bucket rate (CALS-02)
_MIN_CATEGORY_BUCKET_SAMPLE = 20

# Map horizon days -> resolved_markets column name
_HORIZON_COLUMN: dict[int, str] = {
    1: "price_at_1d",
    7: "price_at_7d",
    14: "price_at_14d",
    30: "price_at_30d",
    60: "price_at_60d",
}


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
    clob_token_id: str | None = None  # YES CLOB token ID (for fetching price history)
    price_at_1d: float | None = None   # YES price 1 day before resolution
    price_at_7d: float | None = None   # YES price 7 days before resolution
    price_at_14d: float | None = None  # YES price 14 days before resolution
    price_at_30d: float | None = None  # YES price 30 days before resolution
    price_at_60d: float | None = None  # YES price 60 days before resolution


@dataclass
class BaseBucket:
    """A 10pp price bucket for the calibration table."""

    lower: int   # e.g. 60
    upper: int   # e.g. 70
    label: str   # e.g. "60-70%"
    count: int   # total resolved markets in bucket
    yes_count: int  # markets that resolved YES
    yes_rate: float | None  # yes_count / count, or None if count == 0


@dataclass
class CategoryBaseRate:
    """Overall YES resolution rate for a category of politics markets."""

    category: str          # "all", "elections", "conflict", "leadership", "other"
    yes_rate: float        # empirical YES resolution rate
    count: int             # total resolved markets
    yes_count: int         # markets that resolved YES


# Keyword patterns for subcategory classification
_SUBCATEGORY_KEYWORDS: dict[str, list[str]] = {
    "elections": [
        "elect", "win the", "nominee", "primary", "vote", "ballot",
        "caucus", "runoff", "parliamentary",
    ],
    "conflict": [
        "war", "invade", "invasion", "military", "nato", "sanction",
        "strike", "troops", "ceasefire", "annex",
    ],
    "leadership": [
        "resign", "impeach", "cabinet", "approval", "out by",
        "removed", "step down",
    ],
}


def classify_subcategory(question: str) -> str:
    """Classify a market question into a politics subcategory."""
    q = question.lower()
    for subcat, keywords in _SUBCATEGORY_KEYWORDS.items():
        if any(kw in q for kw in keywords):
            return subcat
    return "other"


# ---------------------------------------------------------------------------
# SQLite helpers
# ---------------------------------------------------------------------------

def _get_db(db_path: str | None = None) -> sqlite3.Connection:
    """Return a SQLite connection with WAL mode and the resolved_markets table.

    Creates the database and table if they don't exist yet. Idempotent migrations add
    multi-horizon price columns and the market_snapshots table if absent.
    The ``data/`` directory is created automatically.
    """
    if db_path is None:
        db_path = _DEFAULT_DB_PATH

    # Ensure data directory exists (skip for :memory: test DBs)
    if db_path != ":memory:":
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)

    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA journal_mode=WAL")

    # Base table — created on first use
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

    # Idempotent migration: add multi-horizon price columns if missing
    existing_cols = {
        row[1] for row in conn.execute("PRAGMA table_info(resolved_markets)").fetchall()
    }
    for col_name, col_type in [
        ("clob_token_id", "TEXT"),
        ("price_at_1d", "REAL"),
        ("price_at_7d", "REAL"),
        ("price_at_14d", "REAL"),
        ("price_at_30d", "REAL"),
        ("price_at_60d", "REAL"),
    ]:
        if col_name not in existing_cols:
            conn.execute(
                f"ALTER TABLE resolved_markets ADD COLUMN {col_name} {col_type}"
            )

    # Forward-looking snapshot table: captures YES prices of open markets on each weekly run.
    # When a market eventually resolves, horizon prices can be reconstructed from these
    # snapshots (e.g., a snapshot 14 days before end_date provides price_at_14d).
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS market_snapshots (
            condition_id TEXT NOT NULL,
            snapshot_date TEXT NOT NULL,
            yes_price REAL NOT NULL,
            PRIMARY KEY (condition_id, snapshot_date)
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

            # Extract lastTradePrice — may be 0 for recently-settled markets
            last_trade = mraw.get("lastTradePrice") or 0
            try:
                last_trade = float(last_trade)
            except (ValueError, TypeError):
                last_trade = 0.0

            # Inject fields for Market model compatibility
            mraw_copy = dict(mraw)
            mraw_copy["winning_outcome"] = resolution
            mraw_copy["category"] = category
            # Override outcomePrices with lastTradePrice for the YES token so that
            # Market.tokens[0].price reflects the pre-settlement price, not 0/1.
            # When lastTradePrice is 0, use 0.5 placeholder — actual price comes
            # from price_at_1d via CLOB API.
            display_price = last_trade if last_trade > 0.0 else 0.5
            no_price = round(1.0 - display_price, 6)
            mraw_copy["outcomePrices"] = json.dumps(
                [str(display_price), str(no_price)]
            )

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


def _extract_yes_token_id(market: Market) -> str | None:
    """Extract the YES CLOB token ID from a Market (for price history fetching)."""
    for token in market.tokens:
        if token.outcome.strip().lower() == "yes":
            return token.token_id
    if market.tokens:
        return market.tokens[0].token_id
    return None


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


async def _fetch_horizon_price(
    http: httpx.AsyncClient,
    token_id: str,
    horizon_days: int,
    end_date: datetime,
) -> float | None:
    """Fetch the YES token price at `horizon_days` before the market's end_date.

    Uses the Polymarket CLOB /prices-history endpoint (publicly accessible, no auth).
    Fetches a 1-day window centered on the target timestamp and returns the last
    available price within that window.

    Data source decision: The CLOB /prices-history endpoint is the primary source.
    It requires a CLOB token_id (not condition_id) and returns minute-resolution
    candles in windows up to 15 days. For horizons > 15 days, a single request
    centered on the target date suffices (we just need one price point per horizon).

    Returns:
        float: YES price (0.0-1.0) at the horizon timestamp, or None if unavailable
        (pre-CLOB market, API error, or no data for that timestamp).
    """
    if not token_id:
        return None

    # Target timestamp: end_date minus horizon_days
    target_dt = end_date - timedelta(days=horizon_days)
    # Fetch a 1-day window around the target (±12 hours)
    start_ts = int((target_dt - timedelta(hours=12)).timestamp())
    end_ts = int((target_dt + timedelta(hours=12)).timestamp())

    try:
        response = await http.get(
            f"{_CLOB_BASE_URL}/prices-history",
            params={
                "market": token_id,
                "startTs": start_ts,
                "endTs": end_ts,
                "fidelity": 60,  # 60-minute resolution
            },
        )
        response.raise_for_status()
        data = response.json()
        history = data.get("history", [])
        if not history:
            return None
        # Return the last available price in the window (closest to target date)
        last_entry = history[-1]
        price = float(last_entry.get("p", 0.0))
        # Sanity check: price must be in [0, 1]
        if price < 0.0 or price > 1.0:
            return None
        return price
    except Exception:  # noqa: BLE001
        logger.debug(
            "Failed to fetch horizon price for token_id=%s horizon=%dd",
            token_id,
            horizon_days,
        )
        return None


async def _fetch_all_horizon_prices(
    http: httpx.AsyncClient,
    token_id: str,
    end_date: datetime,
    rate_limit_delay: float = 0.2,
) -> dict[int, float | None]:
    """Fetch prices at all four horizons (7, 14, 30, 60 days) before end_date.

    Args:
        http: Shared httpx client.
        token_id: CLOB YES token ID for the market.
        end_date: Market resolution date.
        rate_limit_delay: Seconds to wait between API calls to avoid throttling.

    Returns:
        Dict mapping horizon_days -> price (or None if unavailable).
    """
    result: dict[int, float | None] = {}
    for horizon in (1, 7, 14, 30, 60):
        price = await _fetch_horizon_price(http, token_id, horizon, end_date)
        result[horizon] = price
        if rate_limit_delay > 0:
            await asyncio.sleep(rate_limit_delay)
    return result


async def backfill_horizon_prices(
    db_path: str | None = None,
    conn: sqlite3.Connection | None = None,
    rate_limit_delay: float = 0.2,
) -> int:
    """Backfill horizon prices for existing resolved markets that have NULL horizon prices.

    Fetches price_at_7d, price_at_14d, price_at_30d, price_at_60d from the CLOB API
    for markets that have a clob_token_id and end_date but missing horizon prices.

    Args:
        db_path: Path to calibration DB.
        conn: Optional pre-opened connection (used in tests).
        rate_limit_delay: Seconds between API calls.

    Returns:
        Number of markets updated.
    """
    close_conn = conn is None
    if conn is None:
        conn = _get_db(db_path=db_path)

    # Find markets with token ID and end_date but missing any horizon price
    rows = conn.execute(
        """
        SELECT condition_id, clob_token_id, end_date
        FROM resolved_markets
        WHERE clob_token_id IS NOT NULL
          AND end_date IS NOT NULL
          AND (price_at_1d IS NULL OR price_at_7d IS NULL OR price_at_14d IS NULL
               OR price_at_30d IS NULL OR price_at_60d IS NULL)
        """
    ).fetchall()

    if not rows:
        logger.info("No markets need horizon price backfill.")
        if close_conn:
            conn.close()
        return 0

    logger.info("Backfilling horizon prices for %d markets...", len(rows))
    updated = 0

    async with httpx.AsyncClient(timeout=30.0) as http:
        for condition_id, token_id, end_date_str in rows:
            try:
                end_date = datetime.fromisoformat(end_date_str.replace("Z", "+00:00"))
                if end_date.tzinfo is None:
                    end_date = end_date.replace(tzinfo=timezone.utc)
            except (ValueError, AttributeError):
                continue

            prices = await _fetch_all_horizon_prices(
                http, token_id, end_date, rate_limit_delay=rate_limit_delay
            )

            conn.execute(
                """
                UPDATE resolved_markets
                SET price_at_1d = ?, price_at_7d = ?, price_at_14d = ?, price_at_30d = ?, price_at_60d = ?
                WHERE condition_id = ?
                """,
                (
                    prices.get(1),
                    prices.get(7),
                    prices.get(14),
                    prices.get(30),
                    prices.get(60),
                    condition_id,
                ),
            )
            updated += 1

    conn.commit()
    if close_conn:
        conn.close()

    logger.info("Backfilled horizon prices for %d markets.", updated)
    return updated


# ---------------------------------------------------------------------------
# Collection
# ---------------------------------------------------------------------------

async def collect_resolved_markets(
    db_path: str | None = None,
    max_pages: int = 50,
    conn: sqlite3.Connection | None = None,
    fetch_horizon_prices: bool = False,
) -> int:
    """Fetch resolved politics/geopolitics markets from Gamma API and store them.

    Uses the /events endpoint with politics tag filtering. Idempotent — duplicate
    condition_ids are silently skipped via INSERT OR IGNORE.

    Args:
        db_path: Path to the calibration SQLite database. Defaults to data/calibration.db.
        max_pages: Maximum number of API pages to fetch (100 events/page).
        conn: Optional pre-opened SQLite connection (used in tests).
        fetch_horizon_prices: If True, fetch price_at_7d/14d/30d/60d from CLOB API
            for newly inserted markets (adds ~1s per market due to 4 API calls).

    Returns:
        Number of newly inserted rows.
    """
    close_conn = conn is None
    if conn is None:
        conn = _get_db(db_path=db_path)

    inserted = 0
    updated = 0
    limit = 100
    now = datetime.now(UTC).isoformat()

    # Track existing condition_ids to distinguish inserts from updates
    existing_ids = {
        row[0]
        for row in conn.execute("SELECT condition_id FROM resolved_markets").fetchall()
    }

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
                yes_token_id = _extract_yes_token_id(market)
                end_date_str = (
                    market.end_date.isoformat() if market.end_date else None
                )
                category = market.category or "politics"

                # Fetch horizon prices if requested and we have the needed data
                horizon_prices: dict[int, float | None] = {1: None, 7: None, 14: None, 30: None, 60: None}
                if fetch_horizon_prices and yes_token_id and market.end_date:
                    horizon_prices = await _fetch_all_horizon_prices(
                        http, yes_token_id, market.end_date
                    )

                try:
                    cursor = conn.execute(
                        """
                        INSERT INTO resolved_markets
                        (condition_id, question, final_resolution, last_traded_price,
                         category, end_date, collected_at, clob_token_id,
                         price_at_1d, price_at_7d, price_at_14d, price_at_30d, price_at_60d)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(condition_id) DO UPDATE SET
                            clob_token_id = COALESCE(resolved_markets.clob_token_id, excluded.clob_token_id),
                            price_at_1d = COALESCE(resolved_markets.price_at_1d, excluded.price_at_1d),
                            price_at_7d = COALESCE(resolved_markets.price_at_7d, excluded.price_at_7d),
                            price_at_14d = COALESCE(resolved_markets.price_at_14d, excluded.price_at_14d),
                            price_at_30d = COALESCE(resolved_markets.price_at_30d, excluded.price_at_30d),
                            price_at_60d = COALESCE(resolved_markets.price_at_60d, excluded.price_at_60d)
                        """,
                        (
                            market.condition_id,
                            market.question,
                            resolution,
                            yes_price,
                            category,
                            end_date_str,
                            now,
                            yes_token_id,
                            horizon_prices.get(1),
                            horizon_prices.get(7),
                            horizon_prices.get(14),
                            horizon_prices.get(30),
                            horizon_prices.get(60),
                        ),
                    )
                    if market.condition_id in existing_ids:
                        updated += cursor.rowcount
                    else:
                        inserted += cursor.rowcount
                        existing_ids.add(market.condition_id)
                except sqlite3.IntegrityError:
                    pass  # Already exists — idempotent

            conn.commit()

    if close_conn:
        conn.close()

    logger.info("Inserted %d new, updated %d existing resolved markets.", inserted, updated)
    return inserted


# ---------------------------------------------------------------------------
# Calibration table computation
# ---------------------------------------------------------------------------

def compute_base_rate_table(
    db_path: str | None = None,
    conn: sqlite3.Connection | None = None,
    horizon: int | None = None,
    category: str | None = None,
) -> list[BaseBucket]:
    """Compute the calibration table from stored resolved markets.

    Returns 8 BaseBucket objects (10-20% through 80-90%), each showing the
    YES resolution rate for markets whose price fell in that bucket.

    Args:
        db_path: Path to calibration DB. Defaults to data/calibration.db.
        conn: Optional pre-opened SQLite connection (used in tests).
        horizon: Calibration horizon in days (7, 14, 30, or 60). When None (default),
            uses ``last_traded_price`` for full backwards compatibility.
            When a horizon is specified, uses the corresponding ``price_at_Xd`` column
            and skips rows where that column is NULL.
        category: Optional category slug (e.g. 'electoral-politics'). When provided,
            filters rows to only those WHERE category = ?. When None (default), includes
            all rows — identical to prior behavior.

    Returns:
        List of 8 BaseBucket objects sorted by lower bound.

    Raises:
        ValueError: If horizon is provided but not one of {7, 14, 30, 60}.
    """
    if horizon is not None and horizon not in _VALID_HORIZONS:
        raise ValueError(
            f"Invalid horizon {horizon!r}. Must be one of {sorted(_VALID_HORIZONS)} or None."
        )

    close_conn = conn is None
    if conn is None:
        conn = _get_db(db_path=db_path)

    if horizon is None:
        price_col = "COALESCE(price_at_1d, last_traded_price)"
        if category is not None:
            rows = conn.execute(
                f"SELECT {price_col}, final_resolution FROM resolved_markets "  # noqa: S608
                "WHERE category = ?",
                (category,),
            ).fetchall()
        else:
            rows = conn.execute(
                f"SELECT {price_col}, final_resolution FROM resolved_markets"  # noqa: S608
            ).fetchall()
    else:
        price_col = _HORIZON_COLUMN[horizon]
        if category is not None:
            rows = conn.execute(
                f"SELECT {price_col}, final_resolution FROM resolved_markets "  # noqa: S608
                f"WHERE {price_col} IS NOT NULL AND category = ?",
                (category,),
            ).fetchall()
        else:
            rows = conn.execute(
                f"SELECT {price_col}, final_resolution FROM resolved_markets "  # noqa: S608
                f"WHERE {price_col} IS NOT NULL"
            ).fetchall()

    if close_conn:
        conn.close()

    # Build bucket accumulators: {lower: [total, yes_count]}
    buckets: dict[int, list[int]] = {lower: [0, 0] for lower in _BUCKET_LOWERS}

    for price, resolution in rows:
        if price is None or price < 0.10 or price >= 0.90:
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
    horizon: int | None = None,
    market_question: str | None = None,
    category: str | None = None,
) -> tuple[float | None, int, str]:
    """Look up the empirical YES resolution rate for a market at the given price.

    Uses bucket-level calibration when sufficient data exists (>= 10 markets
    in bucket). Falls back to category-level base rate when bucket data is
    insufficient, using subcategory if the market question is provided.

    When category is provided:
    - First checks category-filtered bucket (threshold: _MIN_CATEGORY_BUCKET_SAMPLE=20)
    - If insufficient, falls back to the GLOBAL bucket (threshold: _MIN_BUCKET_SAMPLE=10)
      with source="global_fallback"
    - If global bucket also insufficient, falls through to subcategory/category fallback

    Args:
        price: The YES token price (0.0-1.0 scale).
        db_path: Path to calibration DB. Defaults to data/calibration.db.
        conn: Optional pre-opened SQLite connection (used in tests).
        horizon: Calibration horizon in days (7, 14, 30, or 60). When None (default),
            uses last_traded_price — backwards compatible.
        market_question: Market question text for subcategory classification.
        category: Optional category slug. When provided, first tries category-specific
            bucket rate with 20-sample threshold, then global bucket with 10-sample
            threshold (source='global_fallback'). When None, uses existing behavior.

    Returns:
        (yes_rate, sample_count, source) — yes_rate is None if price is outside
        the 10-90% range. source is "bucket", "global_fallback", "subcategory",
        "category", or "none".
    """
    if price < 0.10 or price >= 0.90:
        return (None, 0, "none")

    bucket_lower = int(price * 100) // 10 * 10

    if category is not None:
        # Step 1: Try category-filtered bucket
        cat_buckets = compute_base_rate_table(
            db_path=db_path, conn=conn, horizon=horizon, category=category,
        )
        for bucket in cat_buckets:
            if bucket.lower == bucket_lower:
                if bucket.count >= _MIN_CATEGORY_BUCKET_SAMPLE and bucket.yes_rate is not None:
                    return (bucket.yes_rate, bucket.count, "bucket")
                break

        # Step 2: Fall back to global bucket (category=None)
        global_buckets = compute_base_rate_table(
            db_path=db_path, conn=conn, horizon=horizon, category=None,
        )
        for bucket in global_buckets:
            if bucket.lower == bucket_lower:
                if bucket.count >= _MIN_BUCKET_SAMPLE and bucket.yes_rate is not None:
                    return (bucket.yes_rate, bucket.count, "global_fallback")
                break

        # Step 3: Fall through to subcategory/category fallback (same as category=None path)
        cat_rates = get_category_base_rates(db_path=db_path, conn=conn)
        if market_question:
            subcat = classify_subcategory(market_question)
            subcat_rate = cat_rates.get(subcat)
            if subcat_rate and subcat_rate.count >= _MIN_BUCKET_SAMPLE:
                return (subcat_rate.yes_rate, subcat_rate.count, "subcategory")
        all_rate = cat_rates.get("all")
        if all_rate and all_rate.count > 0:
            return (all_rate.yes_rate, all_rate.count, "category")
        return (None, 0, "none")

    # category=None: existing behavior unchanged
    buckets = compute_base_rate_table(db_path=db_path, conn=conn, horizon=horizon)

    for bucket in buckets:
        if bucket.lower == bucket_lower:
            if bucket.count >= _MIN_BUCKET_SAMPLE and bucket.yes_rate is not None:
                return (bucket.yes_rate, bucket.count, "bucket")
            break

    # Fallback: category-level base rate
    cat_rates = get_category_base_rates(db_path=db_path, conn=conn)

    # Try subcategory first if question provided
    if market_question:
        subcat = classify_subcategory(market_question)
        subcat_rate = cat_rates.get(subcat)
        if subcat_rate and subcat_rate.count >= _MIN_BUCKET_SAMPLE:
            return (subcat_rate.yes_rate, subcat_rate.count, "subcategory")

    # Fall back to overall category rate
    all_rate = cat_rates.get("all")
    if all_rate and all_rate.count > 0:
        return (all_rate.yes_rate, all_rate.count, "category")

    return (None, 0, "none")


def get_category_base_rates(
    db_path: str | None = None,
    conn: sqlite3.Connection | None = None,
) -> dict[str, CategoryBaseRate]:
    """Compute overall and per-subcategory YES resolution rates.

    Returns a dict keyed by subcategory name ("all", "elections", "conflict",
    "leadership", "other") with CategoryBaseRate values.
    """
    close_conn = conn is None
    if conn is None:
        conn = _get_db(db_path=db_path)

    rows = conn.execute(
        "SELECT question, final_resolution FROM resolved_markets"
    ).fetchall()

    if close_conn:
        conn.close()

    # Accumulate counts: {subcategory: [total, yes_count]}
    accum: dict[str, list[int]] = {"all": [0, 0]}
    for question, resolution in rows:
        subcat = classify_subcategory(question)
        if subcat not in accum:
            accum[subcat] = [0, 0]
        accum[subcat][0] += 1
        if resolution == "YES":
            accum[subcat][1] += 1
        accum["all"][0] += 1
        if resolution == "YES":
            accum["all"][1] += 1

    result: dict[str, CategoryBaseRate] = {}
    for cat, (total, yes_count) in accum.items():
        result[cat] = CategoryBaseRate(
            category=cat,
            yes_rate=yes_count / total if total > 0 else 0.0,
            count=total,
            yes_count=yes_count,
        )

    return result


# ---------------------------------------------------------------------------
# Snapshot collection for active markets
# ---------------------------------------------------------------------------


async def snapshot_active_markets(
    db_path: str | None = None,
    conn: sqlite3.Connection | None = None,
    max_pages: int = 50,
) -> int:
    """Snapshot current YES prices for all active politics/geopolitics markets.

    Stores a daily snapshot in market_snapshots table. When these markets
    eventually resolve, their horizon prices can be reconstructed from
    snapshots taken X days before resolution.

    Returns:
        Number of snapshots inserted.
    """
    close_conn = conn is None
    if conn is None:
        conn = _get_db(db_path=db_path)

    today = datetime.now(UTC).strftime("%Y-%m-%d")
    inserted = 0

    async with httpx.AsyncClient(timeout=30.0) as http:
        for page in range(max_pages):
            offset = page * 100
            try:
                response = await http.get(
                    f"{_GAMMA_BASE_URL}/events",
                    params={
                        "closed": "false",
                        "limit": "100",
                        "offset": str(offset),
                    },
                )
                response.raise_for_status()
            except httpx.HTTPError:
                logger.warning("snapshot: HTTP error at page %d — stopping.", page)
                break

            raw = response.json()
            if not isinstance(raw, list) or len(raw) == 0:
                break

            for event in raw:
                if not isinstance(event, dict) or not _is_politics_event(event):
                    continue

                for mraw in event.get("markets", []) or []:
                    if not isinstance(mraw, dict):
                        continue

                    condition_id = mraw.get("conditionId")
                    if not condition_id:
                        continue

                    # Extract YES price from outcomePrices
                    prices = _parse_outcome_prices(
                        mraw.get("outcomePrices", "[]")
                    )
                    if not prices:
                        continue

                    yes_price = prices[0]
                    # Skip markets at extreme prices (already settled or near-certainty)
                    if yes_price < 0.01 or yes_price > 0.99:
                        continue

                    try:
                        cursor = conn.execute(
                            """
                            INSERT OR IGNORE INTO market_snapshots
                            (condition_id, snapshot_date, yes_price)
                            VALUES (?, ?, ?)
                            """,
                            (condition_id, today, yes_price),
                        )
                        inserted += cursor.rowcount
                    except sqlite3.IntegrityError:
                        pass  # Already snapshotted today

            conn.commit()

    logger.info("Snapshotted %d active politics markets for %s.", inserted, today)

    if close_conn:
        conn.close()

    return inserted


def reconstruct_horizon_prices(
    db_path: str | None = None,
    conn: sqlite3.Connection | None = None,
) -> int:
    """Reconstruct horizon prices for resolved markets using snapshot history.

    When a market resolves, looks up snapshots taken 1/7/14/30/60 days before
    end_date and fills in the corresponding price_at_Xd columns.

    Returns:
        Number of markets updated.
    """
    close_conn = conn is None
    if conn is None:
        conn = _get_db(db_path=db_path)

    # Find resolved markets that have snapshots but missing horizon prices
    markets = conn.execute(
        """
        SELECT rm.condition_id, rm.end_date
        FROM resolved_markets rm
        WHERE rm.end_date IS NOT NULL
          AND (rm.price_at_1d IS NULL OR rm.price_at_7d IS NULL
               OR rm.price_at_14d IS NULL OR rm.price_at_30d IS NULL
               OR rm.price_at_60d IS NULL)
          AND EXISTS (
              SELECT 1 FROM market_snapshots ms
              WHERE ms.condition_id = rm.condition_id
          )
        """
    ).fetchall()

    if not markets:
        if close_conn:
            conn.close()
        return 0

    updated = 0
    for condition_id, end_date_str in markets:
        try:
            end_date = datetime.fromisoformat(end_date_str.replace("Z", "+00:00"))
        except (ValueError, AttributeError):
            continue

        any_filled = False
        for horizon_days, col_name in _HORIZON_COLUMN.items():
            # Check if this column is already filled
            current = conn.execute(
                f"SELECT {col_name} FROM resolved_markets WHERE condition_id = ?",  # noqa: S608
                (condition_id,),
            ).fetchone()
            if current and current[0] is not None:
                continue

            # Look for snapshot closest to (end_date - horizon_days)
            target_date = (end_date - timedelta(days=horizon_days)).strftime("%Y-%m-%d")
            # Allow ±1 day tolerance
            snapshot = conn.execute(
                """
                SELECT yes_price FROM market_snapshots
                WHERE condition_id = ?
                  AND snapshot_date BETWEEN date(?, '-1 day') AND date(?, '+1 day')
                ORDER BY ABS(julianday(snapshot_date) - julianday(?))
                LIMIT 1
                """,
                (condition_id, target_date, target_date, target_date),
            ).fetchone()

            if snapshot:
                conn.execute(
                    f"UPDATE resolved_markets SET {col_name} = ? WHERE condition_id = ?",  # noqa: S608
                    (snapshot[0], condition_id),
                )
                any_filled = True

        if any_filled:
            updated += 1

    conn.commit()
    if close_conn:
        conn.close()

    logger.info("Reconstructed horizon prices for %d markets from snapshots.", updated)
    return updated


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

@click.group()
def base_rates_cli() -> None:
    """Historical base rates for politics/geopolitics markets."""


@base_rates_cli.command("collect")
@click.option("--max-pages", default=50, help="Maximum API pages to fetch (100 events/page).")
@click.option(
    "--backfill-prices",
    is_flag=True,
    default=False,
    help="After collection, backfill horizon prices for existing markets missing them.",
)
def collect_cmd(max_pages: int, backfill_prices: bool) -> None:
    """Fetch resolved markets and store in calibration DB."""
    console.print("[bold]Fetching resolved politics/geopolitics markets...[/bold]")
    count = asyncio.run(collect_resolved_markets(max_pages=max_pages))
    console.print(f"[green]Collected {count} new resolved markets[/green]")

    if backfill_prices:
        console.print("[bold]Backfilling horizon prices for existing markets...[/bold]")
        updated = asyncio.run(backfill_horizon_prices())
        console.print(f"[green]Updated horizon prices for {updated} markets[/green]")


def _show_horizon_table(
    buckets: list[BaseBucket],
    title: str,
    global_buckets: list[BaseBucket] | None = None,
) -> None:
    """Render a single calibration table for display.

    Args:
        buckets: Bucket list to display (category-filtered or global).
        title: Table title string.
        global_buckets: When provided, add a "Fallback" column that marks
            buckets with fewer than _MIN_CATEGORY_BUCKET_SAMPLE samples as
            "[dim]global[/dim]", indicating the system will fall back to the
            global bucket rate for those price ranges.
    """
    total = sum(b.count for b in buckets)
    table = Table(
        title=f"{title} (n={total})",
        show_header=True,
        header_style="bold",
    )
    table.add_column("Bucket", style="cyan", width=10)
    table.add_column("Markets", justify="right", width=9)
    table.add_column("YES Rate", justify="right", width=10)
    if global_buckets is not None:
        table.add_column("Fallback", justify="left", width=10)

    # Build lookup for global buckets by lower bound
    global_by_lower: dict[int, BaseBucket] = {}
    if global_buckets is not None:
        for gb in global_buckets:
            global_by_lower[gb.lower] = gb

    for bucket in buckets:
        if bucket.yes_rate is None:
            rate_str = "N/A"
            style = ""
        else:
            rate_str = f"{bucket.yes_rate:.1%}"
            style = "green" if bucket.count > 5 else ""

        if global_buckets is not None:
            # Mark bucket as using global fallback when category sample is below threshold
            if bucket.count < _MIN_CATEGORY_BUCKET_SAMPLE:
                fallback_str = "[dim]global[/dim]"
            else:
                fallback_str = ""
            table.add_row(
                bucket.label,
                str(bucket.count),
                rate_str,
                fallback_str,
                style=style,
            )
        else:
            table.add_row(
                bucket.label,
                str(bucket.count),
                rate_str,
                style=style,
            )

    console.print(table)


@base_rates_cli.command("show")
@click.option(
    "--horizon",
    default="all",
    type=click.Choice(["all", "1", "7", "14", "30", "60"], case_sensitive=False),
    help="Horizon to display: 1, 7, 14, 30, 60 days before resolution, or 'all' (default).",
)
@click.option(
    "--category",
    default=None,
    help="Filter calibration table to a specific Polymarket category slug (e.g. electoral-politics).",
)
def show_cmd(horizon: str, category: str | None) -> None:
    """Display calibration table(s) with historical resolution rates."""
    # Determine which horizons to show
    if horizon == "all":
        horizons_to_show: list[int | None] = [None, 1, 7, 14, 30, 60]
    else:
        horizons_to_show = [int(horizon)]

    if category is not None:
        # --- Category-filtered mode ---
        # Check whether any data exists for this category across all horizons
        all_category_totals = []
        for h in horizons_to_show:
            cat_buckets = compute_base_rate_table(horizon=h, category=category)
            all_category_totals.append(sum(b.count for b in cat_buckets))

        if sum(all_category_totals) == 0:
            # No category data — graceful message + show global as fallback
            console.print(
                f"[yellow]No data found for category '{category}'. "
                "No category-specific markets in calibration DB. "
                "Showing global rates as fallback.[/yellow]"
            )
            console.print()
            any_data = False
            for h in horizons_to_show:
                global_buckets = compute_base_rate_table(horizon=h, category=None)
                total = sum(b.count for b in global_buckets)
                if h is None:
                    title = "Historical Base Rates — 1d before resolution (fallback: last traded)"
                else:
                    title = f"Historical Base Rates — {h} days before resolution"
                if total == 0:
                    console.print(f"[dim]{title}: no data[/dim]")
                else:
                    any_data = True
                    _show_horizon_table(global_buckets, title)
                    console.print()
            if not any_data:
                console.print(
                    "[yellow]No data yet. Run `py -m scout.base_rates collect` first.[/yellow]"
                )
            return

        # Category data exists — display with fallback column
        any_data = False
        for h in horizons_to_show:
            cat_buckets = compute_base_rate_table(horizon=h, category=category)
            global_buckets = compute_base_rate_table(horizon=h, category=None)
            total = sum(b.count for b in cat_buckets)

            if h is None:
                title = f"Historical Base Rates — category: {category} — 1d before resolution (fallback: last traded)"
            else:
                title = f"Historical Base Rates — category: {category} — {h} days before resolution"

            if total == 0:
                console.print(f"[dim]{title}: no data[/dim]")
            else:
                any_data = True
                _show_horizon_table(cat_buckets, title, global_buckets=global_buckets)
                console.print()

        if not any_data:
            console.print(
                "[yellow]No data yet. Run `py -m scout.base_rates collect` first.[/yellow]"
            )
        return

    # --- Default mode (no category filter): existing behavior unchanged ---
    any_data = False
    for h in horizons_to_show:
        buckets = compute_base_rate_table(horizon=h)
        total = sum(b.count for b in buckets)

        if h is None:
            title = "Historical Base Rates — 1d before resolution (fallback: last traded)"
        else:
            title = f"Historical Base Rates — {h} days before resolution"

        if total == 0:
            console.print(f"[dim]{title}: no data[/dim]")
        else:
            any_data = True
            _show_horizon_table(buckets, title)
            console.print()

    if not any_data:
        console.print(
            "[yellow]No data yet. Run `py -m scout.base_rates collect` first.[/yellow]"
        )

    # Always show category base rates as context
    cat_rates = get_category_base_rates()
    if cat_rates.get("all") and cat_rates["all"].count > 0:
        console.print()
        cat_table = Table(
            title="Category Base Rates (fallback when bucket n < 10)",
            show_header=True,
            header_style="bold",
        )
        cat_table.add_column("Category", style="cyan", width=15)
        cat_table.add_column("Markets", justify="right", width=9)
        cat_table.add_column("YES Rate", justify="right", width=10)

        for cat_name in ["all", "elections", "conflict", "leadership", "other"]:
            cr = cat_rates.get(cat_name)
            if cr and cr.count > 0:
                style = "green" if cr.count >= _MIN_BUCKET_SAMPLE else ""
                cat_table.add_row(
                    cr.category,
                    str(cr.count),
                    f"{cr.yes_rate:.1%}",
                    style=style,
                )

        console.print(cat_table)


@base_rates_cli.command("snapshot-prices")
@click.option("--max-pages", default=50, help="Maximum API pages to fetch.")
def snapshot_prices_cmd(max_pages: int) -> None:
    """Snapshot current YES prices for active politics markets."""
    console.print("[bold]Snapshotting active politics market prices...[/bold]")
    count = asyncio.run(snapshot_active_markets(max_pages=max_pages))
    console.print(f"[green]Recorded {count} market price snapshots[/green]")

    # Reconstruct horizon prices for any newly-resolved markets
    reconstructed = reconstruct_horizon_prices()
    if reconstructed > 0:
        console.print(
            f"[green]Reconstructed horizon prices for {reconstructed} "
            f"resolved markets from snapshots[/green]"
        )


@base_rates_cli.command("stats")
def stats_cmd() -> None:
    """Show calibration data statistics."""
    conn = _get_db()

    total = conn.execute("SELECT COUNT(*) FROM resolved_markets").fetchone()[0]
    yes = conn.execute(
        "SELECT COUNT(*) FROM resolved_markets WHERE final_resolution='YES'"
    ).fetchone()[0]
    snapshots = conn.execute("SELECT COUNT(*) FROM market_snapshots").fetchone()[0]
    snapshot_markets = conn.execute(
        "SELECT COUNT(DISTINCT condition_id) FROM market_snapshots"
    ).fetchone()[0]

    console.print(f"[bold]Resolved markets:[/bold] {total}")
    console.print(f"[bold]YES resolutions:[/bold] {yes} ({yes/total*100:.1f}%)" if total > 0 else "")
    console.print(f"[bold]Price snapshots:[/bold] {snapshots} across {snapshot_markets} markets")

    # Show category breakdown
    cat_rates = get_category_base_rates(conn=conn)
    for cat_name in ["elections", "conflict", "leadership", "other"]:
        cr = cat_rates.get(cat_name)
        if cr:
            console.print(f"  {cat_name}: {cr.count} markets, {cr.yes_rate:.1%} YES")

    conn.close()


if __name__ == "__main__":
    base_rates_cli()
