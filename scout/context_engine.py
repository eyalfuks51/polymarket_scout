"""Context aggregation engine for Polymarket v2.0 pipeline.

Calls Claude Sonnet via CLI subprocess to produce a structured context report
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
import platform
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from scout.domain_registry import DomainProfile

logger = logging.getLogger("scout.context_engine")


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_MODEL = "sonnet"
_MAX_TOKENS = 2048
_ADJ_MAX = 0.10   # Maximum LLM adjustment magnitude (±10pp)
_CLAUDE_BIN = shutil.which("claude") or "claude"
_IS_WINDOWS = platform.system() == "Windows"
_TIMEOUT = 300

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
    llm_provider: str = "claude"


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


def _parse_response(raw_text: str) -> ContextReport:
    """Parse CLI result text into a ContextReport.

    Accepts the string from the CLI JSON wrapper's 'result' field,
    parses JSON, validates fields, and clamps llm_adjustment to [-0.10, +0.10].

    Args:
        raw_text: The raw text string returned by the Claude CLI (result field).

    Returns:
        Populated ContextReport.

    Raises:
        ValueError: If JSON parsing fails or required fields are missing.
    """
    data = _extract_json(raw_text)

    if data is None:
        raise ValueError(
            f"Failed to parse JSON from CLI response. First 300 chars: {raw_text[:300]}"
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
        raise ValueError(f"CLI response missing required fields: {missing}")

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


async def generate_context_report(market, domain_profile: "DomainProfile | None" = None) -> ContextReport:
    """Generate a structured context report for a Polymarket market.

    Calls Claude Sonnet via CLI subprocess with web search instruction to
    gather current news, historical analogies, and resolution nuances. Returns
    a ContextReport with a bounded llm_adjustment in [-0.10, +0.10].

    Args:
        market: MarketData instance from scout.market_data.
        domain_profile: Optional DomainProfile for domain-specific prompt injection.
            When None (default), behavior is identical to pre-v2.1. When provided,
            context_system_prompt and context_focus_areas are appended to the system
            section of full_prompt.

    Returns:
        ContextReport with all fields populated and llm_adjustment clamped.

    Raises:
        ValueError: If the CLI response cannot be parsed or the call fails.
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

Search the web for recent news and information relevant to this market before responding.
Please provide your structured context analysis in the required JSON format.
"""

    # Use asyncio.to_thread to wrap the sync CLI subprocess call in async interface
    def _call_api() -> ContextReport:
        # Build system section — append domain guidance when profile is provided
        system = SYSTEM_PROMPT
        if domain_profile and domain_profile.context_system_prompt:
            system = system + "\n\n" + domain_profile.context_system_prompt
        if domain_profile and domain_profile.context_focus_areas:
            focus_lines = "\n".join(f"- {a}" for a in domain_profile.context_focus_areas)
            system = system + "\n\nDomain Focus Areas:\n" + focus_lines
        # Prepend system section to user prompt (CLI has no --system flag)
        full_prompt = system + "\n\n" + user_prompt

        cmd = [
            _CLAUDE_BIN,
            "-p",
            "--model", _MODEL,
            "--output-format", "json",
            "--dangerously-skip-permissions",
        ]

        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            shell=_IS_WINDOWS,
        )

        try:
            stdout, stderr = proc.communicate(input=full_prompt, timeout=_TIMEOUT)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            raise ValueError(f"Claude CLI timed out after {_TIMEOUT}s for context_engine")

        if proc.returncode != 0:
            raise ValueError(
                f"Claude CLI returned non-zero exit code {proc.returncode}. "
                f"stderr: {stderr[:500] if stderr else ''}"
            )

        # Parse the CLI JSON wrapper: {"result": "...", "input_tokens": N, ...}
        data = json.loads(stdout)
        result_text = data.get("result", "")
        return _parse_response(result_text)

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
