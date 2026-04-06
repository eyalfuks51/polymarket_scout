"""Structural filter gate for Polymarket v2.0 pipeline.

Provides FilterResult and run_structural_filters() that enforce v2.0 thresholds:
  - Probability band: 10-90%
  - Minimum liquidity: $10,000
  - Resolution window: 7-365 days
  - Allowed categories: politics, geopolitics, elections, world, foreign-policy, and related

Collects ALL rejection reasons (no short-circuit) following the RulesEngine
pattern from scout/analysis/rules.py.

Usage:
    py -m scout.filters <condition_id>
"""

from __future__ import annotations

import asyncio
import logging
import sys
from dataclasses import dataclass, field

from scout.market_data import MarketData

logger = logging.getLogger("scout.filters")


# ---------------------------------------------------------------------------
# Category whitelist
# ---------------------------------------------------------------------------

POLITICS_CATEGORIES: frozenset[str] = frozenset({
    # Direct politics
    "politics",
    "geopolitics",
    "elections",
    "primaries",
    "nov-4-elections",
    "us-presidential-election",
    "global-elections",
    "world-elections",
    "senate-elections",
    "primary-elections",
    "midterms",

    # US government/policy
    "congress",
    "supreme-court",
    "scotus",
    "us-government",
    "trump-presidency",
    "tariffs",
    "executive-orders",
    "government-shutdown",
    "debt-ceiling",
    "immigration",
    "gun-control",
    "abortion",
    "healthcare-policy",

    # Political figures
    "trump",
    "donald-trump",
    "kamala",
    "kamala-harris",
    "biden",
    "joe-biden",
    "vance",
    "jd-vance",
    "obama",
    "elon-musk",
    "desantis",
    "ron-desantis",
    "nikki-haley",
    "vivek-ramaswamy",
    "rfk",
    "robert-kennedy",
    "newsom",
    "gavin-newsom",
    "pete-buttigieg",

    # International politics / geopolitics
    "ukraine",
    "russia",
    "gaza",
    "israel",
    "china",
    "taiwan",
    "iran",
    "north-korea",
    "india",
    "brazil",
    "mexico",
    "nato",
    "eu",
    "european-union",
    "united-nations",
    "middle-east",
    "africa",
    "world",
    "world-affairs",
    "foreign-policy",
    "macro-geopolitics",
    "military-action",
    "war",
    "conflict",
    "sanctions",
    "diplomacy-ceasefire",

    # Economic policy
    "fed",
    "federal-reserve",
    "fed-rates",
    "interest-rate",
    "interest-rates",
    "inflation",
    "gdp",
    "recession",
    "economy",
    "economic-policy",
    "trade",
    "trade-war",
    "fiscal-policy",
    "monetary-policy",
    "stimulus",
    "treasury",
    "bonds",

    # Nuclear / conflict
    "nuclear",
    "nuke",
    "combats",

    # Legal / fraud / investigations
    "fraud",
    "minnesota-fraud",
    "epstein",
    "indictment",
    "impeachment",
    "investigation",
    "trial",
    "court",
    "legal",

    # Policy areas
    "climate",
    "climate-change",
    "energy-policy",
    "crypto-regulation",
    "ai-regulation",
    "tech-policy",
    "education-policy",
    "social-security",
    "medicare",

    # Legacy display-name values from older Gamma events API category field
    "us politics",
    "political",
    "global politics",
    "us-current-affairs",
    "ukraine & russia",
})


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

MAX_SPREAD: float = 0.08  # Maximum acceptable bid/ask spread (8 cents)


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------


@dataclass
class FilterConfig:
    """v2.0 structural filter thresholds.

    All values are v2.0 spec — NOT the same as v1.0 RulesConfig.
    """

    min_price: float = 0.10
    max_price: float = 0.90
    min_liquidity: float = 10_000.0
    min_days_to_resolution: int = 7
    max_days_to_resolution: int = 365
    allowed_categories: list[str] = field(
        default_factory=lambda: list(POLITICS_CATEGORIES)
    )
    min_description_length: int = 50  # For ambiguity check (DATA-04)
    max_spread: float = 0.08  # Maximum acceptable bid/ask spread


# ---------------------------------------------------------------------------
# Result
# ---------------------------------------------------------------------------


@dataclass
class FilterResult:
    """Result of running structural filters on a market.

    ambiguity_warning is a warning only — it does NOT cause rejection.
    """

    passed: bool
    rejection_reasons: list[str] = field(default_factory=list)
    ambiguity_warning: str | None = None


# ---------------------------------------------------------------------------
# Filter runner
# ---------------------------------------------------------------------------


def run_structural_filters(
    market: MarketData,
    config: FilterConfig | None = None,
) -> FilterResult:
    """Run all v2.0 structural filters on a market.

    Collects ALL rejection reasons (no short-circuit). Returns a FilterResult
    with passed=True only if all checks pass. Separately checks ambiguity
    (absent/short resolution criteria) which issues a warning but never rejects.

    Args:
        market: MarketData to evaluate.
        config: FilterConfig with v2.0 thresholds. Uses defaults if not provided.

    Returns:
        FilterResult with passed flag, list of rejection reasons, and optional
        ambiguity warning.
    """
    if config is None:
        config = FilterConfig()

    rejection_reasons: list[str] = []

    # 1. Price band check (uses market_price = YES token midpoint from CLOB)
    price = market.market_price
    if price < config.min_price or price > config.max_price:
        min_pct = int(config.min_price * 100)
        max_pct = int(config.max_price * 100)
        rejection_reasons.append(
            f"Market price {price:.2f} outside {min_pct}-{max_pct}% probability band"
        )
        logger.debug(
            "Price filter FAIL: %.2f outside [%.2f, %.2f]",
            price, config.min_price, config.max_price,
        )

    # 2. Liquidity check
    if market.liquidity < config.min_liquidity:
        rejection_reasons.append(
            f"Liquidity ${market.liquidity:,.0f} below ${config.min_liquidity:,.0f} minimum"
        )
        logger.debug(
            "Liquidity filter FAIL: $%.0f < $%.0f",
            market.liquidity,
            config.min_liquidity,
        )

    # 3. Time horizon check
    days = market.days_to_resolution
    if days is None:
        rejection_reasons.append("No resolution date set")
        logger.debug("Time horizon filter FAIL: no end_date")
    elif days < config.min_days_to_resolution:
        rejection_reasons.append(
            f"Resolution in {days} days, below {config.min_days_to_resolution}-day minimum"
        )
        logger.debug(
            "Time horizon filter FAIL: %d days < %d day minimum",
            days,
            config.min_days_to_resolution,
        )
    elif days > config.max_days_to_resolution:
        rejection_reasons.append(
            f"Resolution in {days} days, exceeds {config.max_days_to_resolution}-day maximum"
        )
        logger.debug(
            "Time horizon filter FAIL: %d days > %d day maximum",
            days,
            config.max_days_to_resolution,
        )

    # 4. Category check (case-insensitive, O(1) set lookup)
    category = market.category
    allowed_set = {c.lower() for c in config.allowed_categories}
    if category is None or category.lower() not in allowed_set:
        allowed_display = ", ".join(sorted(config.allowed_categories))
        cat_display = f"'{category}'" if category is not None else "None"
        rejection_reasons.append(
            f"Category {cat_display} not in allowed list: {allowed_display}"
        )
        logger.debug("Category filter FAIL: %s not in allowed_set", category)

    # 5. Spread check (fail-closed: spread=None means CLOB data unavailable → reject)
    if market.spread is None:
        rejection_reasons.append("Spread data unavailable: CLOB call failed")
        logger.debug("Spread filter FAIL: spread is None (no CLOB data)")
    elif market.spread > config.max_spread:
        rejection_reasons.append(
            f"Spread too wide: {market.spread:.1%} > {config.max_spread:.1%}"
        )
        logger.debug(
            "Spread filter FAIL: %.4f > %.4f",
            market.spread,
            config.max_spread,
        )

    # 6. Ambiguity check — WARNING ONLY, does not reject
    ambiguity_warning: str | None = None
    criteria = market.resolution_criteria or ""
    if not criteria:
        ambiguity_warning = "Resolution criteria absent"
        logger.debug("Ambiguity warning: resolution criteria absent")
    elif len(criteria) < config.min_description_length:
        ambiguity_warning = (
            f"Resolution criteria suspiciously short ({len(criteria)} chars, "
            f"expected >= {config.min_description_length})"
        )
        logger.debug(
            "Ambiguity warning: description too short (%d chars)", len(criteria)
        )

    passed = len(rejection_reasons) == 0
    logger.info(
        "Structural filters for %s: %s (%d rejection reasons)",
        market.condition_id,
        "PASS" if passed else "FAIL",
        len(rejection_reasons),
    )

    return FilterResult(
        passed=passed,
        rejection_reasons=rejection_reasons,
        ambiguity_warning=ambiguity_warning,
    )


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------


def _main() -> None:
    """CLI entry point: print PASS/FAIL with reasons for a condition_id."""
    if len(sys.argv) < 2:
        print("Usage: py -m scout.filters <condition_id>")
        sys.exit(1)

    condition_id = sys.argv[1]

    async def _run() -> None:
        from scout.market_data import MarketNotFoundError, fetch_market_data

        try:
            market = await fetch_market_data(condition_id)
        except MarketNotFoundError as exc:
            try:
                from rich.console import Console
                Console().print(f"[red]Error:[/red] {exc}")
            except ImportError:
                print(f"Error: {exc}")
            sys.exit(1)

        result = run_structural_filters(market)

        try:
            from rich.console import Console

            console = Console()

            if result.passed:
                status = "[bold green]PASS[/bold green]"
            else:
                status = "[bold red]FAIL[/bold red]"

            console.print(f"\nStructural filter result: {status}")
            console.print(f"Market: {market.question}")

            if result.rejection_reasons:
                console.print("\n[red]Rejection reasons:[/red]")
                for reason in result.rejection_reasons:
                    console.print(f"  - {reason}")

            if result.ambiguity_warning:
                console.print(f"\n[yellow]Warning:[/yellow] {result.ambiguity_warning}")
        except ImportError:
            status = "PASS" if result.passed else "FAIL"
            print(f"\nResult: {status}")
            print(f"Market: {market.question}")
            if result.rejection_reasons:
                print("\nRejection reasons:")
                for reason in result.rejection_reasons:
                    print(f"  - {reason}")
            if result.ambiguity_warning:
                print(f"\nWarning: {result.ambiguity_warning}")

    asyncio.run(_run())


if __name__ == "__main__":
    _main()
