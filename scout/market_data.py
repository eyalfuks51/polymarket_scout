"""Market data fetcher for Polymarket v2.0 pipeline.

Provides MarketData dataclass and fetch_market_data() for resolving any
Polymarket market (by URL or condition_id) into fully typed structured data
with a fresh CLOB midpoint price.

Usage:
    py -m scout.market_data <url_or_condition_id>
"""

from __future__ import annotations

import asyncio
import logging
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlparse

from scout.clients.clob import ClobClient
from scout.clients.gamma import GammaClient

logger = logging.getLogger("scout.market_data")


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class MarketNotFoundError(Exception):
    """Raised when a market cannot be found by its condition_id or URL."""


# ---------------------------------------------------------------------------
# MarketData dataclass
# ---------------------------------------------------------------------------


@dataclass
class MarketData:
    """Structured market data for the v2.0 pipeline.

    All downstream phases (base rates, fair value, debate) consume this type.
    Uses @dataclass (not Pydantic) for internal v2.0 types.
    """

    condition_id: str
    question: str
    description: str
    category: str | None
    market_price: float  # YES token midpoint from CLOB
    volume_24h: float
    liquidity: float
    end_date: datetime | None
    resolution_criteria: str  # First 500 chars of description
    tokens: list[dict]  # [{token_id, outcome, price}]
    spread: float | None = None  # bid/ask spread from CLOB, None if unavailable

    @property
    def days_to_resolution(self) -> int | None:
        """Days from now until end_date, or None if end_date is absent."""
        if self.end_date is None:
            return None
        now = datetime.now(UTC)
        # Ensure end_date is timezone-aware
        end = self.end_date
        if end.tzinfo is None:
            end = end.replace(tzinfo=UTC)
        delta = end - now
        return max(0, int(delta.total_seconds() / 86400))

    @property
    def yes_price(self) -> float:
        """Price of the YES outcome token, 0.0 if not found."""
        for token in self.tokens:
            outcome = token.get("outcome", "")
            if isinstance(outcome, str) and outcome.upper() == "YES":
                price = token.get("price", 0.0)
                return float(price) if price is not None else 0.0
        return 0.0


# ---------------------------------------------------------------------------
# URL parser
# ---------------------------------------------------------------------------


def parse_polymarket_url(url_or_id: str) -> str:
    """Extract condition_id or market slug from a Polymarket URL or return as-is.

    Polymarket URL formats:
    - https://polymarket.com/event/{event_slug}/{market_slug}?tid={condition_id}
    - https://polymarket.com/event/{event_slug}/{market_slug}
    - https://polymarket.com/event/{event_slug}

    If the input contains "polymarket.com":
    - If `tid` query param is present, returns it as the condition_id.
    - Otherwise extracts the last path segment (market slug or event slug).

    If the input does not look like a URL, returns it unchanged (condition_id
    or slug passed directly).

    Args:
        url_or_id: A Polymarket URL, condition_id, or market slug.

    Returns:
        A condition_id or slug string for use with GammaClient.
    """
    if "polymarket.com" not in url_or_id:
        return url_or_id

    parsed = urlparse(url_or_id)

    # Check for tid= query parameter first (most precise)
    query_params = parse_qs(parsed.query)
    tid_values = query_params.get("tid", [])
    if tid_values:
        return tid_values[0]

    # No tid — extract the last non-empty path segment
    path_parts = [p for p in parsed.path.split("/") if p]
    if path_parts:
        return path_parts[-1]

    return url_or_id


# ---------------------------------------------------------------------------
# Fetcher
# ---------------------------------------------------------------------------


async def fetch_market_data(url_or_id: str) -> MarketData:
    """Fetch structured market data for a Polymarket market.

    Resolves URLs and condition_ids to a fully populated MarketData with a
    fresh CLOB midpoint price for the YES token.

    Args:
        url_or_id: Polymarket URL or raw condition_id.

    Returns:
        MarketData with all fields populated.

    Raises:
        MarketNotFoundError: If no market is found for the given identifier.
    """
    condition_id = parse_polymarket_url(url_or_id)
    logger.info("Fetching market data for: %s", condition_id)

    gamma = GammaClient()
    clob = ClobClient()

    try:
        market = await gamma.fetch_market_by_condition(condition_id)
        if market is None:
            raise MarketNotFoundError(
                f"No market found for condition_id: {condition_id!r}"
            )

        # Get fresh midpoint price from CLOB for the YES token
        yes_token_id: str | None = None
        for token in market.tokens:
            outcome = getattr(token, "outcome", "") or ""
            if outcome.upper() == "YES":
                yes_token_id = getattr(token, "token_id", None)
                break

        spread: float | None = None
        if yes_token_id:
            market_price = await clob.get_midpoint(yes_token_id)
            try:
                spread = await clob.get_spread(yes_token_id)
            except Exception:
                logger.warning(
                    "Could not fetch spread for %s — skipping spread filter",
                    condition_id,
                )
        else:
            # Fall back to first token or 0.0
            market_price = market.tokens[0].price if market.tokens else 0.0
            logger.warning(
                "No YES token found for market %s; using price %.4f",
                condition_id,
                market_price,
            )

        # Build token dicts
        tokens = [
            {
                "token_id": getattr(t, "token_id", ""),
                "outcome": getattr(t, "outcome", ""),
                "price": getattr(t, "price", 0.0),
            }
            for t in market.tokens
        ]

        # Resolution criteria = first 500 chars of description
        description = market.description or ""
        resolution_criteria = description[:500]

        return MarketData(
            condition_id=market.condition_id,
            question=market.question,
            description=description,
            category=market.category,
            market_price=market_price,
            volume_24h=market.volume_24h,
            liquidity=market.liquidity,
            end_date=market.end_date,
            resolution_criteria=resolution_criteria,
            tokens=tokens,
            spread=spread,
        )
    finally:
        await gamma.close()
        await clob.close()


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------


def _main() -> None:
    """CLI entry point: print formatted MarketData for a URL or condition_id."""
    if len(sys.argv) < 2:
        print("Usage: py -m scout.market_data <url_or_condition_id>")
        sys.exit(1)

    url_or_id = sys.argv[1]

    try:
        from rich.console import Console
        from rich.table import Table

        console = Console()
    except ImportError:
        # Rich not available — plain print fallback
        async def _run() -> None:
            md = await fetch_market_data(url_or_id)
            print(f"Condition ID: {md.condition_id}")
            print(f"Question:     {md.question}")
            print(f"Category:     {md.category}")
            print(f"Price (YES):  {md.market_price:.4f}")
            print(f"Liquidity:    ${md.liquidity:,.0f}")
            print(f"Volume 24h:   ${md.volume_24h:,.0f}")
            print(f"Days to res:  {md.days_to_resolution}")
            print(f"Resolution:   {md.resolution_criteria[:100]}...")

        asyncio.run(_run())
        return

    async def _run_rich() -> None:
        try:
            md = await fetch_market_data(url_or_id)
        except MarketNotFoundError as exc:
            console.print(f"[red]Error:[/red] {exc}")
            sys.exit(1)

        table = Table(title="Market Data", show_header=True, header_style="bold cyan")
        table.add_column("Field", style="cyan")
        table.add_column("Value")

        table.add_row("Condition ID", md.condition_id)
        table.add_row("Question", md.question)
        table.add_row("Category", md.category or "(none)")
        table.add_row("Price (YES)", f"{md.market_price:.4f}")
        table.add_row("Liquidity", f"${md.liquidity:,.0f}")
        table.add_row("Volume 24h", f"${md.volume_24h:,.0f}")
        table.add_row("Days to Resolution", str(md.days_to_resolution))
        table.add_row(
            "Resolution Criteria",
            md.resolution_criteria[:120] + ("..." if len(md.resolution_criteria) > 120 else ""),
        )

        console.print(table)

    asyncio.run(_run_rich())


if __name__ == "__main__":
    _main()
