"""Context aggregation engine for Polymarket v2.0 pipeline.

Calls Claude Sonnet with web search to produce a structured context report
(news summary, comparable events, resolution nuances, structural factors) and
a bounded LLM adjustment [-0.10, +0.10] for any Polymarket market.

This is the LLM intelligence layer of the v2.0 fair value pipeline. The
generated adjustment is passed to compute_fair_value() in Phase 19 pipeline:
    report = await generate_context_report(market)
    result = compute_fair_value(market.market_price, llm_adjustment=report.llm_adjustment)

System design principle: Claude acts as a CONTEXT AGGREGATOR, not a probability
oracle. It provides structured qualitative context and a bounded adjustment
recommendation. The system prompt enforces this role explicitly.

Usage:
    py -m scout.context_engine <condition_id_or_url>
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import sys
from dataclasses import dataclass

import anthropic

logger = logging.getLogger("scout.context_engine")


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_MODEL = "claude-sonnet-4-20250514"
_MAX_TOKENS = 2048
_MAX_SEARCH_USES = 5
_ADJ_MAX = 0.10   # Maximum LLM adjustment magnitude (±10pp)

# ---------------------------------------------------------------------------
# System prompt — enforces context aggregator role
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """You are a context aggregator for prediction markets, NOT a probability oracle.

Do NOT output a probability estimate. Your job is to provide structured context
and a bounded adjustment recommendation based on current news, historical analogies,
resolution nuances, and structural market factors.

You MUST respond with a single valid JSON object matching this schema exactly:

{
  "news_summary": [
    "Recent news bullet 1",
    "Recent news bullet 2",
    "Recent news bullet 3",
    "Recent news bullet 4 (optional)",
    "Recent news bullet 5 (optional)"
  ],
  "comparable_events": [
    "Historical analogy 1 with outcome",
    "Historical analogy 2 with outcome"
  ],
  "resolution_nuances": "Analysis of resolution criteria — what exactly triggers YES vs NO.",
  "structural_factors": [
    "Market structure observation 1",
    "Market structure observation 2"
  ],
  "llm_adjustment": 0.05,
  "adjustment_reasoning": "Explicit reasoning for adjustment direction and magnitude."
}

Rules:
- news_summary: 3-5 bullet strings covering the most relevant recent news
- comparable_events: 1-3 historical analogies with known outcomes
- resolution_nuances: single string analyzing the resolution criteria carefully
- structural_factors: 1-4 observations about market structure, timing, or mechanics
- llm_adjustment: a float in [-0.10, +0.10] representing how much to shift the
  market-implied probability (positive = market underpriced YES, negative = overpriced)
- adjustment_reasoning: explicit reasoning for the direction and magnitude chosen

Do NOT include any text outside the JSON object. Output only the JSON.
"""

# ---------------------------------------------------------------------------
# ContextReport dataclass
# ---------------------------------------------------------------------------


@dataclass
class ContextReport:
    """Result of context aggregation for a Polymarket market.

    Fields:
        news_summary: 3-5 bullet strings of recent relevant news.
        comparable_events: Historical analogies with outcomes.
        resolution_nuances: Analysis of what triggers YES vs NO resolution.
        structural_factors: Market structure observations.
        llm_adjustment: Clamped adjustment in [-0.10, +0.10]. Positive = market
            underprices YES; negative = market overprices YES.
        adjustment_reasoning: Explicit reasoning for direction and magnitude.
    """

    news_summary: list[str]
    comparable_events: list[str]
    resolution_nuances: str
    structural_factors: list[str]
    llm_adjustment: float
    adjustment_reasoning: str


# ---------------------------------------------------------------------------
# JSON extraction helper
# ---------------------------------------------------------------------------


def _extract_json(text: str) -> dict | None:
    """Extract a JSON object from text that may contain preamble or markdown.

    Tries a direct parse first. If that fails, finds the first '{' and last '}'
    and parses the substring — handles cases where the LLM wraps JSON in
    markdown fences or explanatory text.
    """
    text = text.strip()
    # Fast path: output is already clean JSON
    try:
        result = json.loads(text)
        return result if isinstance(result, dict) else None
    except (json.JSONDecodeError, ValueError):
        pass

    # Strip markdown code fences if present
    if "```" in text:
        text = re.sub(r"```(?:json)?\s*\n?", "", text).strip()
        try:
            result = json.loads(text)
            return result if isinstance(result, dict) else None
        except (json.JSONDecodeError, ValueError):
            pass

    # Last resort: find outer braces
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and start < end:
        try:
            result = json.loads(text[start : end + 1])
            return result if isinstance(result, dict) else None
        except (json.JSONDecodeError, ValueError):
            pass

    return None


# ---------------------------------------------------------------------------
# Response parser
# ---------------------------------------------------------------------------


def _parse_response(response) -> ContextReport:
    """Parse Anthropic API response into a ContextReport.

    Extracts text content blocks (skips tool_use / web_search_tool_result blocks),
    parses JSON, validates fields, and clamps llm_adjustment to [-0.10, +0.10].

    Args:
        response: anthropic.types.Message response object.

    Returns:
        Populated ContextReport.

    Raises:
        ValueError: If JSON parsing fails or required fields are missing.
    """
    # Collect text from all text-type content blocks
    text_parts = []
    for block in response.content:
        if getattr(block, "type", None) == "text":
            text_parts.append(block.text)

    if not text_parts:
        raise ValueError(
            "No text content blocks found in API response. "
            f"Content types: {[getattr(b, 'type', None) for b in response.content]}"
        )

    full_text = "\n".join(text_parts)
    data = _extract_json(full_text)

    if data is None:
        raise ValueError(
            f"Failed to parse JSON from API response. First 300 chars: {full_text[:300]}"
        )

    # Extract and validate fields
    required_fields = [
        "news_summary",
        "comparable_events",
        "resolution_nuances",
        "structural_factors",
        "llm_adjustment",
        "adjustment_reasoning",
    ]
    missing = [f for f in required_fields if f not in data]
    if missing:
        raise ValueError(f"API response missing required fields: {missing}")

    # Clamp llm_adjustment to [-0.10, +0.10] (defense in depth)
    raw_adjustment = float(data["llm_adjustment"])
    clamped_adjustment = max(-_ADJ_MAX, min(_ADJ_MAX, raw_adjustment))

    if abs(raw_adjustment) > _ADJ_MAX:
        logger.warning(
            "LLM returned llm_adjustment=%.4f outside bounds — clamped to %.4f",
            raw_adjustment,
            clamped_adjustment,
        )

    return ContextReport(
        news_summary=list(data["news_summary"]),
        comparable_events=list(data["comparable_events"]),
        resolution_nuances=str(data["resolution_nuances"]),
        structural_factors=list(data["structural_factors"]),
        llm_adjustment=clamped_adjustment,
        adjustment_reasoning=str(data["adjustment_reasoning"]),
    )


# ---------------------------------------------------------------------------
# Core function
# ---------------------------------------------------------------------------


async def generate_context_report(market) -> ContextReport:
    """Generate a structured context report for a Polymarket market.

    Calls Claude Sonnet (claude-sonnet-4-20250514) with web search enabled to
    gather current news, historical analogies, and resolution nuances. Returns
    a ContextReport with a bounded llm_adjustment in [-0.10, +0.10].

    Args:
        market: MarketData instance from scout.market_data.

    Returns:
        ContextReport with all fields populated and llm_adjustment clamped.

    Raises:
        ValueError: If the API response cannot be parsed.
        anthropic.APIError: If the Anthropic API call fails.
    """
    # Format end date for display
    if market.end_date is not None:
        end_date_str = market.end_date.strftime("%Y-%m-%d")
    else:
        end_date_str = "Unknown"

    market_price_pct = market.market_price * 100

    user_prompt = f"""Analyze this Polymarket prediction market and provide structured context.

Market Question: {market.question}

Current Market Price: {market_price_pct:.1f}% (YES token implied probability)

Resolution Criteria:
{market.resolution_criteria}

Resolution Date: {end_date_str}

Please search for recent news and information relevant to this market, then provide
your structured context analysis in the required JSON format.
"""

    # Use asyncio.to_thread to wrap the sync Anthropic SDK in async interface
    def _call_api() -> ContextReport:
        client = anthropic.Anthropic()
        response = client.messages.create(
            model=_MODEL,
            max_tokens=_MAX_TOKENS,
            system=SYSTEM_PROMPT,
            tools=[
                {
                    "type": "web_search_20250305",
                    "name": "web_search",
                    "max_uses": _MAX_SEARCH_USES,
                }
            ],
            messages=[{"role": "user", "content": user_prompt}],
        )
        return _parse_response(response)

    return await asyncio.to_thread(_call_api)


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------


def _run_cli(condition_id: str) -> None:
    """Fetch market data, generate context report, display Rich panel."""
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
        market = asyncio.run(fetch_market_data(condition_id))
    except Exception as exc:  # noqa: BLE001
        console.print(f"[red]Failed to fetch market data: {exc}[/red]")
        sys.exit(1)

    console.print("[dim]Generating context report (searching the web)...[/dim]")
    try:
        report = asyncio.run(generate_context_report(market))
    except Exception as exc:  # noqa: BLE001
        console.print(f"[red]Failed to generate context report: {exc}[/red]")
        sys.exit(1)

    # --- Build Rich display ---
    lines = []

    lines.append(("Market:         ", "bold"))
    lines.append((market.question + "\n", ""))

    lines.append(("\nNews Summary\n", "bold cyan"))
    for i, bullet in enumerate(report.news_summary, 1):
        lines.append((f"  {i}. {bullet}\n", ""))

    lines.append(("\nComparable Events\n", "bold cyan"))
    for bullet in report.comparable_events:
        lines.append((f"  • {bullet}\n", ""))

    lines.append(("\nResolution Nuances\n", "bold cyan"))
    lines.append((f"  {report.resolution_nuances}\n", "dim"))

    lines.append(("\nStructural Factors\n", "bold cyan"))
    for factor in report.structural_factors:
        lines.append((f"  • {factor}\n", ""))

    lines.append(("\nLLM Adjustment:  ", "bold"))
    adj_pct = report.llm_adjustment * 100
    adj_sign = "+" if adj_pct >= 0 else ""
    if report.llm_adjustment > 0:
        adj_color = "green"
    elif report.llm_adjustment < 0:
        adj_color = "red"
    else:
        adj_color = "white"
    lines.append((f"{adj_sign}{adj_pct:.1f} pp\n", adj_color))

    lines.append(("\nAdjustment Reasoning\n", "bold"))
    lines.append((f"  {report.adjustment_reasoning}\n", "dim"))

    content = Text.assemble(*lines)
    console.print(
        Panel(content, title="[bold]Context Report[/bold]", border_style="blue")
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Generate a context report for a Polymarket market.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  py -m scout.context_engine 0x1234...abcd
  py -m scout.context_engine https://polymarket.com/event/will-fed-raise-rates
        """,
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
