"""CLI bridge: export-candidates and import-recommendations commands.

Module-level helper functions are defined first so pipeline.py can import
them directly without needing a Click context.
"""

from __future__ import annotations

import asyncio
import datetime
import json
import logging
import os
import platform
import sys

import click
import uvicorn
from rich.console import Console
from sqlalchemy.orm import Session

from scout.analysis.rules import RulesEngine
from scout.clients.clob import ClobClient
from scout.clients.gamma import GammaClient
from scout.config import RulesConfig
from scout.db.engine import get_session
from scout.db.models import MarketRow, MarketSnapshotRow, RecommendationRow
from scout.logging_setup import setup_logging
from scout.base_rates import base_rates_cli
from scout.cli.display import safe_text
from scout.trading.calibration import CalibrationTracker
from scout.trading.executor import PaperTradeExecutor
from scout.trading.portfolio import PortfolioManager

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Module-level helper functions (importable by pipeline.py and others)
# ---------------------------------------------------------------------------


def get_candidates_from_db(
    session: Session,
    limit: int = 50,
    binary_only: bool = True,
) -> list[dict]:
    """Query active markets with their latest snapshot.

    Args:
        session: SQLAlchemy Session to use for queries.
        limit: Maximum number of markets to return.
        binary_only: If True, only include markets with exactly 2 outcomes
            (binary markets). Currently a placeholder — token filtering
            is deferred to Phase 3 when token data is available.

    Returns:
        List of dicts with condition_id, question, description,
        hours_to_expiry, category, slug, yes_price, no_price,
        volume_24h, liquidity.
    """
    now = datetime.datetime.now(datetime.UTC)
    # SQLite stores datetimes as naive strings; strip tzinfo for a valid comparison.
    now_naive = now.replace(tzinfo=None)

    # Subquery: latest scanned_at per condition_id
    from sqlalchemy import func, select

    latest_subq = (
        select(
            MarketSnapshotRow.condition_id,
            func.max(MarketSnapshotRow.scanned_at).label("latest_scanned_at"),
        )
        .group_by(MarketSnapshotRow.condition_id)
        .subquery()
    )

    rows = (
        session.query(MarketRow, MarketSnapshotRow)
        .join(
            latest_subq,
            MarketRow.condition_id == latest_subq.c.condition_id,
        )
        .join(
            MarketSnapshotRow,
            (MarketSnapshotRow.condition_id == latest_subq.c.condition_id)
            & (MarketSnapshotRow.scanned_at == latest_subq.c.latest_scanned_at),
        )
        .filter(MarketRow.active.is_(True))
        .filter(MarketRow.end_date > now_naive)
        .limit(limit)
        .all()
    )

    candidates = []
    for market, snapshot in rows:
        # Compute hours to expiry; handle naive datetimes from SQLite
        end_date = market.end_date
        if end_date.tzinfo is None:
            end_date = end_date.replace(tzinfo=datetime.UTC)
        delta = end_date - now
        hours_to_expiry = delta.total_seconds() / 3600.0

        candidates.append(
            {
                "condition_id": market.condition_id,
                "question": market.question,
                "description": market.description,
                "hours_to_expiry": hours_to_expiry,
                "category": market.category,
                "slug": market.slug,
                "yes_price": snapshot.yes_price,
                "no_price": snapshot.no_price,
                "volume_24h": snapshot.volume_24h,
                "liquidity": snapshot.liquidity,
            }
        )

    return candidates


def deactivate_expired_markets(session: Session) -> int:
    """Set active=False for markets whose end_date has passed.

    Returns:
        Count of markets deactivated.
    """
    # SQLite stores datetimes as naive strings; strip tzinfo for a valid comparison.
    now_naive = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
    expired = (
        session.query(MarketRow)
        .filter(MarketRow.active.is_(True), MarketRow.end_date <= now_naive)
        .all()
    )
    for market in expired:
        market.active = False
    if expired:
        session.commit()
        logger.info("Deactivated %d expired markets", len(expired))
    return len(expired)


def upsert_recommendations(session: Session, recommendations: list[dict]) -> int:
    """Upsert AI-generated recommendations into the DB.

    For each recommendation dict:
    - Validates required fields are present.
    - Skips LOW confidence records (AI-04).
    - If an active RecommendationRow exists for the same condition_id,
      updates it in place (no duplicates).
    - Otherwise inserts a new row.
    - Commits at the end.

    Args:
        session: SQLAlchemy Session to use.
        recommendations: List of recommendation dicts with keys:
            condition_id, side, ai_probability, market_price, edge,
            confidence, reasoning, composite_score (optional).

    Returns:
        Count of upserted (inserted or updated) records.
    """
    required_fields = {
        "condition_id",
        "side",
        "ai_probability",
        "market_price",
        "edge",
        "confidence",
        "reasoning",
    }

    upserted = 0

    for rec in recommendations:
        # Validate required fields
        missing = required_fields - set(rec.keys())
        if missing:
            logger.warning("Skipping record missing fields %s: %s", missing, rec)
            continue

        # AI-04: Skip LOW confidence
        if rec["confidence"] == "LOW":
            logger.warning(
                "Skipping LOW confidence recommendation for condition_id=%s",
                rec["condition_id"],
            )
            continue

        # Skip SKIP side — not a tradeable signal
        if rec["side"].upper() == "SKIP":
            logger.warning(
                "Skipping SKIP recommendation for condition_id=%s",
                rec["condition_id"],
            )
            continue

        # Upsert: check for existing active recommendation
        existing = (
            session.query(RecommendationRow)
            .filter_by(condition_id=rec["condition_id"], status="active")
            .first()
        )

        if existing is not None:
            # Update in place
            existing.side = rec["side"]
            existing.ai_probability = rec["ai_probability"]
            existing.market_price = rec["market_price"]
            existing.edge = rec["edge"]
            existing.confidence = rec["confidence"]
            existing.reasoning = rec["reasoning"]
            existing.composite_score = rec.get("composite_score")
        else:
            # Insert new row
            row = RecommendationRow(
                condition_id=rec["condition_id"],
                side=rec["side"],
                ai_probability=rec["ai_probability"],
                market_price=rec["market_price"],
                edge=rec["edge"],
                confidence=rec["confidence"],
                reasoning=rec["reasoning"],
                composite_score=rec.get("composite_score"),
                status="active",
            )
            session.add(row)

        upserted += 1

    session.commit()
    return upserted


# ---------------------------------------------------------------------------
# Async helpers for new CLI commands
# (defined before Click commands so they can be imported without Click context)
# ---------------------------------------------------------------------------


async def _analyze_async(url_or_id: str, dry_run: bool = False) -> None:
    """Async implementation of the analyze command (v2.0 pipeline).

    Runs the full v2.0 pipeline on a single market and displays a Rich panel
    with market info, filter result, context, fair value, and debate.

    Args:
        url_or_id: Polymarket URL or condition_id.
        dry_run: If True, suppress Telegram notifications.
    """
    from rich.panel import Panel
    from rich.table import Table
    from rich.text import Text

    from scout.pipeline import analyze_market

    console = Console()
    console.print(f"[dim]Analyzing market: {url_or_id}[/dim]")

    try:
        report = await analyze_market(url_or_id)
    except Exception as exc:  # noqa: BLE001
        console.print(f"[red]Error:[/red] {exc}")
        return

    market = report.market_data
    fr = report.filter_result

    # --- Market Info panel ---
    days = market.days_to_resolution
    days_str = f"{days} days" if days is not None else "Unknown"

    info_table = Table(show_header=False, box=None, padding=(0, 1))
    info_table.add_column("Field", style="bold cyan", no_wrap=True)
    info_table.add_column("Value")
    info_table.add_row("Question", safe_text(market.question))
    info_table.add_row("Price (YES)", f"{market.market_price:.1%}")
    info_table.add_row("Liquidity", f"${market.liquidity:,.0f}")
    info_table.add_row("Days to Resolution", days_str)
    info_table.add_row("Category", market.category or "(none)")
    try:
        console.print(Panel(info_table, title="[bold]Market Info[/bold]", border_style="cyan"))
    except UnicodeEncodeError:
        logger.warning("Console encoding error printing market info — results in log file")

    # --- Filter Result ---
    if fr.passed:
        filter_status = "[bold green]PASS[/bold green]"
    else:
        filter_status = "[bold red]FAIL[/bold red]"
    console.print(f"\nStructural Filters: {filter_status}")
    if fr.rejection_reasons:
        for reason in fr.rejection_reasons:
            console.print(f"  [red]•[/red] {reason}")
    if fr.ambiguity_warning:
        console.print(f"  [yellow]Warning:[/yellow] {fr.ambiguity_warning}")

    if not fr.passed:
        console.print("\n[dim]Market rejected — no further analysis.[/dim]")
        return

    # --- Context Summary ---
    ctx = report.context
    if ctx is not None:
        ctx_lines = []
        for bullet in ctx.news_summary:
            ctx_lines.append(f"  • {bullet}")
        adj_pct = ctx.llm_adjustment * 100
        adj_sign = "+" if adj_pct >= 0 else ""
        ctx_lines.append(f"\n  LLM Adjustment: {adj_sign}{adj_pct:.1f} pp")
        ctx_lines.append(f"  Reasoning: {ctx.adjustment_reasoning}")
        console.print(
            Panel("\n".join(ctx_lines), title="[bold]Context Summary[/bold]", border_style="blue")
        )

    # --- Fair Value ---
    fv = report.fv_result
    if fv is not None:
        edge_pct = fv.edge * 100
        edge_sign = "+" if edge_pct >= 0 else ""
        edge_color = "green" if fv.edge_sufficient else "yellow"

        fv_table = Table(show_header=False, box=None, padding=(0, 1))
        fv_table.add_column("Field", style="bold", no_wrap=True)
        fv_table.add_column("Value")
        fv_table.add_row("Base Rate", f"{fv.base_rate:.1%}")
        fv_table.add_row("LLM Adjustment", f"{fv.llm_adjustment:+.1%}")
        fv_table.add_row("Fair Value", f"{fv.fair_value:.1%}")
        fv_table.add_row("Edge", f"[{edge_color}]{edge_sign}{edge_pct:.1f} pp[/{edge_color}]")
        fv_table.add_row(
            "Edge Sufficient",
            "[green]YES[/green]" if fv.edge_sufficient else "[red]NO[/red]",
        )
        fv_table.add_row("Confidence Note", fv.confidence_note)
        console.print(
            Panel(fv_table, title="[bold]Fair Value[/bold]", border_style="green")
        )

    # --- Debate Result ---
    debate = report.debate_result
    if debate is not None:
        rec_color = "green" if debate.recommendation == "BUY_YES" else (
            "cyan" if debate.recommendation == "BUY_NO" else "yellow"
        )
        conf_color = "green" if debate.confidence == "HIGH" else (
            "yellow" if debate.confidence == "MEDIUM" else "red"
        )

        debate_table = Table(show_header=False, box=None, padding=(0, 1))
        debate_table.add_column("Field", style="bold", no_wrap=True)
        debate_table.add_column("Value")
        debate_table.add_row("Recommendation", f"[{rec_color}]{debate.recommendation}[/{rec_color}]")
        debate_table.add_row("Confidence", f"[{conf_color}]{debate.confidence}[/{conf_color}]")
        debate_table.add_row("Calibrated Prob", f"{debate.calibrated_prob:.1%}")
        debate_table.add_row("Sizing Tier", debate.sizing_tier)
        debate_table.add_row("Bear Summary", debate.bear_summary)
        debate_table.add_row("Bull Summary", debate.bull_summary)
        debate_table.add_row("Cost (USD)", f"${debate.total_cost_usd:.4f}")
        console.print(
            Panel(debate_table, title="[bold]Debate Result[/bold]", border_style="magenta")
        )

        # Send Telegram alert for BUY signals (non-fatal)
        if debate.recommendation in ("BUY_YES", "BUY_NO"):
            if dry_run:
                console.print(
                    f"[yellow]--dry-run: would send Telegram alert for {market.question[:50]}[/yellow]"
                )
            else:
                import os

                from scout.notifications.telegram import TelegramNotifier

                token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
                chat_id = os.environ.get("TELEGRAM_CHAT_ID", "")
                if token and chat_id:
                    tg = TelegramNotifier(token=token, chat_id=chat_id)
                    try:
                        import asyncio as _asyncio

                        sent = await tg.send_v2_signal(report)
                        if sent:
                            console.print(
                                f"[green]Telegram alert sent for {market.question[:50]}[/green]"
                            )
                    except Exception as tg_exc:  # noqa: BLE001
                        logger.warning("Telegram alert failed: %s", tg_exc)
                    finally:
                        await tg.close()

            # Auto-log paper trade for BUY signals (TRADE-01, non-fatal)
            try:
                from scout.db.engine import get_session as _get_pt_session  # noqa: PLC0415
                from scout.paper_trader import log_buy_signal as _log_buy  # noqa: PLC0415

                pt_session = _get_pt_session()
                try:
                    row = _log_buy(pt_session, report)
                    if row is not None:
                        pt_session.commit()
                        console.print(
                            f"[green]Paper trade logged for {market.question[:50]}[/green]"
                        )
                finally:
                    pt_session.close()
            except Exception as pt_exc:  # noqa: BLE001
                logger.warning("Paper trade logging failed: %s", pt_exc)

    elif fv is not None and not fv.edge_sufficient:
        console.print("\n[dim]Edge insufficient — debate skipped.[/dim]")


def _build_domain_breakdown(reports: list) -> "Table":
    """Build a per-domain breakdown Rich Table from a list of AnalysisReport objects.

    Columns: Domain | Analyzed | Debated | BUY signals | Avg edge

    "Analyzed" = markets that passed structural filters (fv_result is not None).
    "Debated"  = markets that received adversarial debate (debate_result is not None).
    "BUY signals" = markets with recommendation BUY_YES or BUY_NO.
    "Avg edge" = mean abs(edge) across analyzed markets, shown in pp.

    Args:
        reports: List of AnalysisReport objects from scan_markets().

    Returns:
        A Rich Table ready for console.print().
    """
    from collections import defaultdict
    from rich.table import Table
    from scout.domain_registry import get_domain_profile

    # Accumulate per-domain stats: {display_name: [analyzed, debated, buy_count, edges]}
    stats: dict[str, dict] = defaultdict(lambda: {"analyzed": 0, "debated": 0, "buy": 0, "edges": []})

    for r in reports:
        if not r.filter_result.passed:
            continue
        # Resolve domain display name
        category = r.market_data.category or ""
        profile = get_domain_profile(category)
        domain_label = profile.display_name if profile.name != "default" else f"unknown ({category or 'no category'})"

        bucket = stats[domain_label]
        if r.fv_result is not None:
            bucket["analyzed"] += 1
            bucket["edges"].append(abs(r.fv_result.edge))
        if r.debate_result is not None:
            bucket["debated"] += 1
            if r.debate_result.recommendation in ("BUY_YES", "BUY_NO"):
                bucket["buy"] += 1

    table = Table(
        title="Domain Breakdown",
        show_header=True,
        header_style="bold magenta",
    )
    table.add_column("Domain", min_width=20)
    table.add_column("Analyzed", justify="right", width=10)
    table.add_column("Debated", justify="right", width=9)
    table.add_column("BUY Signals", justify="right", width=13)
    table.add_column("Avg Edge", justify="right", width=10)

    for domain_label, bucket in sorted(stats.items()):
        avg_edge_str = (
            f"{sum(bucket['edges']) / len(bucket['edges']) * 100:.1f}pp"
            if bucket["edges"]
            else "—"
        )
        buy_color = "green" if bucket["buy"] > 0 else "dim"
        table.add_row(
            domain_label,
            str(bucket["analyzed"]),
            str(bucket["debated"]),
            f"[{buy_color}]{bucket['buy']}[/{buy_color}]",
            avg_edge_str,
        )

    return table


async def _scan_v2_async(
    output_json: bool,
    phase1_only: bool,
    top_n: int,
    dry_run: bool,
) -> None:
    """Async implementation of the v2.0 scan command.

    Runs the full v2.0 scan pipeline: fetches markets via GammaClient,
    applies v2.0 structural filters, runs context+fair_value (phase 1),
    and optionally debates top candidates (phase 2).

    Args:
        output_json: If True, output JSON instead of Rich table.
        phase1_only: If True, skip debate entirely (cheap Sonnet-only mode).
        top_n: Number of top candidates to debate when phase1_only=False.
        dry_run: If True, suppresses Telegram notifications (CLI flag).
    """
    from scout.pipeline import scan_markets

    console = Console(force_terminal=True)

    if not output_json:
        mode_str = "phase1-only (filters only)" if phase1_only else f"full (deep-analyze top-{top_n} by liquidity)"
        console.print(f"[dim]Running v2.0 scan — {mode_str}...[/dim]")

    try:
        reports = await scan_markets(phase1_only=phase1_only, top_n=top_n, dry_run=dry_run)
    except Exception as exc:  # noqa: BLE001
        console.print(f"[red]Scan failed:[/red] {exc}")
        return

    if output_json:
        import dataclasses
        def _to_dict(obj):
            if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
                return dataclasses.asdict(obj)
            return str(obj)
        click.echo(json.dumps([_to_dict(r) for r in reports], default=str))
        return

    # Build Rich table
    from rich.table import Table

    table = Table(
        title=f"v2.0 Market Scan ({'Phase 1 only' if phase1_only else 'Full'})",
        show_header=True,
        header_style="bold cyan",
    )
    table.add_column("Market", max_width=50, no_wrap=False)
    table.add_column("Price", justify="right")
    table.add_column("Fair Value", justify="right")
    table.add_column("Edge", justify="right")
    table.add_column("Recommendation", justify="center")

    # Sort by edge descending (already sorted by pipeline, but ensure)
    sorted_reports = sorted(
        reports,
        key=lambda r: abs(r.fv_result.edge) if r.fv_result is not None else -1.0,
        reverse=True,
    )

    for r in sorted_reports:
        market_q = safe_text(r.market_data.question)[:50]
        price_str = f"{r.market_data.market_price:.1%}"

        if r.fv_result is not None:
            fv_str = f"{r.fv_result.fair_value:.1%}"
            edge_pct = r.fv_result.edge * 100
            edge_sign = "+" if edge_pct >= 0 else ""
            edge_color = "green" if r.fv_result.edge_sufficient else "dim"
            edge_str = f"[{edge_color}]{edge_sign}{edge_pct:.1f}pp[/{edge_color}]"
        else:
            fv_str = "—"
            edge_str = "—"

        if r.debate_result is not None:
            rec = r.debate_result.recommendation
            rec_color = "green" if rec == "BUY_YES" else ("cyan" if rec == "BUY_NO" else "yellow")
            rec_str = f"[{rec_color}]{rec}[/{rec_color}]"
        elif not r.filter_result.passed:
            rec_str = "[red]FILTERED[/red]"
        else:
            rec_str = "[dim]---[/dim]"

        table.add_row(market_q, price_str, fv_str, edge_str, rec_str)

    try:
        console.print(table)
    except UnicodeEncodeError:
        logger.warning("Console encoding error printing scan table — results in log file")
    passed = sum(1 for r in reports if r.filter_result.passed)
    console.print(
        f"[dim]{len(reports)} markets scanned, {passed} passed filters[/dim]"
    )

    # Per-domain breakdown (additive — does not modify existing summary above)
    analyzed_count = sum(1 for r in reports if r.fv_result is not None)
    if analyzed_count > 0:
        try:
            domain_table = _build_domain_breakdown(reports)
            console.print(domain_table)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Could not render domain breakdown: %s", exc)

    if dry_run:
        console.print("[yellow]--dry-run: Telegram notifications suppressed.[/yellow]")


async def _scan_async(output_json: bool, limit: int) -> None:
    """Async implementation of the scan command.

    Fetches markets from Gamma API, persists to DB, runs analysis pipeline,
    and prints results as a Rich table or JSON.

    Args:
        output_json: If True, output JSON instead of Rich table.
        limit: Maximum number of candidates to pass to analysis.
    """
    from scout.analysis.pipeline import run_analysis
    from scout.cli.daily import _get_current_balance, _persist_markets
    from scout.cli.display import build_scan_table

    config = RulesConfig()
    session = get_session()
    gamma_client = GammaClient()

    try:
        all_markets = await gamma_client.fetch_active_markets()
        filtered_markets = GammaClient.filter_markets(all_markets, config)

        scanned_count = len(all_markets)
        filtered_count = len(all_markets) - len(filtered_markets)

        _persist_markets(session, filtered_markets)

        balance = _get_current_balance(session)
        recommendations, all_analyzed, _usage = await run_analysis(config=config, balance=balance)

        # Sort by edge descending — best opportunities first
        all_analyzed.sort(key=lambda m: m.get("edge", 0.0), reverse=True)

        rec_condition_ids = {r["condition_id"] for r in recommendations}

        if output_json:
            click.echo(json.dumps(all_analyzed, default=str))
        else:
            try:
                Console().print(build_scan_table(
                    all_analyzed, scanned_count, filtered_count, rec_condition_ids,
                ))
            except UnicodeEncodeError:
                logger.warning("Console encoding error printing scan table — results in log file")

    finally:
        await gamma_client.close()
        session.close()


async def _reeval_async() -> list:
    """Async implementation of the reeval command.

    Creates a PositionReEvaluator and evaluates all open positions against fresh
    news, optionally sending Telegram alerts for material probability shifts.

    Returns:
        List of ReevalResult for all successfully re-evaluated positions.
    """
    from scout.analysis.reeval import PositionReEvaluator
    from scout.config import Settings

    session = get_session()
    try:
        evaluator = PositionReEvaluator(session)
        settings = Settings()
        notifier = None
        if settings.telegram_bot_token and settings.telegram_chat_id:
            from scout.notifications.telegram import TelegramNotifier

            notifier = TelegramNotifier(settings.telegram_bot_token, settings.telegram_chat_id)
        try:
            results = await evaluator.evaluate_all_open(notifier=notifier)
        finally:
            if notifier is not None:
                await notifier.close()
        return results
    finally:
        session.close()


async def _update_portfolio_async() -> tuple[int, int]:
    """Async implementation of the update-portfolio command.

    Runs mark-to-market, checks resolutions, and takes a snapshot.

    Returns:
        Tuple of (positions_updated, markets_resolved).
    """
    session = get_session()
    gamma_client = GammaClient()
    clob_client = ClobClient()

    try:
        from scout.cli.daily import _get_current_balance

        balance = _get_current_balance(session)
        calibration_tracker = CalibrationTracker(session)
        portfolio_manager = PortfolioManager(
            session=session,
            calibration_tracker=calibration_tracker,
            balance=balance,
            starting_balance=200.0,
        )

        async def price_fetcher(condition_id: str) -> float:
            snapshot = (
                session.query(MarketSnapshotRow)
                .filter_by(condition_id=condition_id)
                .order_by(MarketSnapshotRow.scanned_at.desc())
                .first()
            )
            if snapshot is not None:
                return snapshot.yes_price
            return 0.5

        positions_updated = await portfolio_manager.mark_to_market(price_fetcher)
        resolved_list = await portfolio_manager.check_resolutions(gamma_client)
        portfolio_manager.take_snapshot()

        return positions_updated, len(resolved_list)

    finally:
        await gamma_client.close()
        await clob_client.close()
        session.close()


# ---------------------------------------------------------------------------
# Click CLI commands (delegate to helpers above)
# ---------------------------------------------------------------------------


@click.group()
def cli() -> None:
    """Scout CLI: tools for the Polymarket analysis pipeline."""


cli.add_command(base_rates_cli, "base-rates")


@click.group()
def domain_cli() -> None:
    """Domain profile inspection commands."""


@domain_cli.command("show")
@click.argument("name")
def show_domain(name: str) -> None:
    """Preview the domain profile that would be injected for a given name or slug.

    NAME can be a domain name ("politics") or a Polymarket category slug
    ("electoral-politics"). Unknown slugs print the default profile with a
    warning.

    Useful for verifying prompt injection content before running a scan.
    """
    from rich.console import Console
    from scout.domain_registry import get_domain_profile, _DEFAULT_PROFILE, _REGISTRY

    console = Console()
    profile = get_domain_profile(name)

    # Secondary lookup: if slug lookup returned default, try matching by profile name.
    # Handles two cases:
    #   exact name match: "politics" -> _POLITICS_PROFILE.name == "politics"
    #   name-prefix slug: "electoral-politics" contains profile name "politics"
    if profile.name == "default":
        seen: set[str] = set()
        for registered_profile in _REGISTRY.values():
            if registered_profile.name in seen:
                continue
            seen.add(registered_profile.name)
            if registered_profile.name == name or registered_profile.name in name:
                profile = registered_profile
                break

    if profile.name == "default" and name not in ("default", "general"):
        console.print(
            f"[yellow]Warning:[/yellow] No registered profile for '{name}' "
            f"— showing default (generic) profile."
        )

    console.print(f"\n[bold cyan]Domain Profile: {profile.display_name}[/bold cyan]")
    console.print(f"  name:                 {profile.name}")
    console.print(f"  base_rate_adjustment: {profile.base_rate_adjustment:+.2f}")
    console.print(f"  category_slugs:       {len(profile.category_slugs)} slug(s) registered")

    console.print("\n[bold]context_system_prompt[/bold]")
    if profile.context_system_prompt:
        console.print(
            f"  {profile.context_system_prompt[:300]}"
            f"{'...' if len(profile.context_system_prompt) > 300 else ''}"
        )
    else:
        console.print("  [dim](empty — default profile)[/dim]")

    console.print(f"\n[bold]context_focus_areas[/bold] ({len(profile.context_focus_areas)} items)")
    for i, area in enumerate(profile.context_focus_areas, 1):
        console.print(f"  {i}. {area[:120]}{'...' if len(area) > 120 else ''}")

    for label, guidance in [
        ("bear_domain_guidance", profile.bear_domain_guidance),
        ("bull_domain_guidance", profile.bull_domain_guidance),
        ("calibrator_domain_guidance", profile.calibrator_domain_guidance),
    ]:
        console.print(f"\n[bold]{label}[/bold]")
        if guidance:
            console.print(
                f"  {guidance[:300]}{'...' if len(guidance) > 300 else ''}"
            )
        else:
            console.print("  [dim](empty — default profile)[/dim]")


cli.add_command(domain_cli, "domain")


@cli.command("export-candidates")
@click.option("--limit", default=50, show_default=True, help="Max markets to export.")
@click.option(
    "--binary-only/--no-binary-only",
    default=True,
    show_default=True,
    help="Only include binary (2-outcome) markets.",
)
def export_candidates(limit: int, binary_only: bool) -> None:
    """Export candidate markets as JSON array to stdout.

    Queries active markets joined with their latest price snapshot and
    outputs a JSON array suitable for piping to Claude Code for analysis.
    """
    session = get_session()
    try:
        data = get_candidates_from_db(session, limit=limit, binary_only=binary_only)
        click.echo(json.dumps(data, default=str))
    finally:
        session.close()


@cli.command("import-recommendations")
@click.argument("file", type=click.File("r"), default="-")
def import_recommendations(file) -> None:  # noqa: ANN001
    """Import AI recommendations from JSON (stdin or file) into DB.

    Reads a JSON array of recommendation objects and upserts them into
    the recommendations table. LOW confidence records are skipped.

    FILE defaults to stdin ('-') for pipeline use.
    """
    try:
        raw = file.read()
        records = json.loads(raw)
    except json.JSONDecodeError as exc:
        click.echo(f"Error: invalid JSON — {exc}", err=True)
        sys.exit(1)

    if not isinstance(records, list):
        click.echo("Error: expected a JSON array at top level.", err=True)
        sys.exit(1)

    session = get_session()
    try:
        count = upsert_recommendations(session, records)
        logger.info("Upserted %d recommendation(s).", count)
        click.echo(f"Upserted {count} recommendation(s).")
    finally:
        session.close()


@cli.command("analyze")
@click.argument("market")
@click.option("--dry-run", is_flag=True, default=False, help="Suppress Telegram notifications.")
def analyze(market: str, dry_run: bool) -> None:
    """Run the v2.0 deep analysis pipeline on a single market.

    MARKET can be a Polymarket URL (https://polymarket.com/event/...) or
    a raw condition_id (0x...).

    Displays a full report: market info, filter result, context summary,
    fair value, and adversarial debate recommendation.
    """
    setup_logging()
    asyncio.run(_analyze_async(market, dry_run=dry_run))


@cli.command("scan")
@click.option("--json", "output_json", is_flag=True, default=False, help="Output JSON instead of Rich table.")
@click.option("--phase1-only", is_flag=True, default=False, help="Sonnet-only screening — no Opus debate calls.")
@click.option("--top-n", default=10, show_default=True, help="Number of top markets (by liquidity) to deep-analyze with context+fv+debate.")
@click.option("--dry-run", is_flag=True, default=False, help="Suppress Telegram notifications.")
def scan(output_json: bool, phase1_only: bool, top_n: int, dry_run: bool) -> None:
    """Fetch and screen all active Polymarket markets using the v2.0 pipeline.

    Phase 1 (always): fetch market data, run structural filters (no LLM calls).

    Phase 2 (unless --phase1-only): rank passing markets by liquidity, run
    context+fair_value (Sonnet) and debate (Opus × 3) on top --top-n only.

    Use --phase1-only for cheap screening without any Claude CLI calls.
    Use --json for machine-readable output (JSON array of AnalysisReport dicts).
    """
    setup_logging()
    asyncio.run(_scan_v2_async(output_json, phase1_only, top_n, dry_run))


@cli.command("scan-v1")
@click.option("--json", "output_json", is_flag=True, default=False, help="Output JSON instead of Rich table.")
@click.option("--limit", default=50, show_default=True, help="Max candidates for analysis.")
def scan_v1(output_json: bool, limit: int) -> None:
    """[Legacy] Run the v1.0 analysis pipeline.

    Fetches markets from the Gamma API, persists them to the DB, runs
    the two-tier v1.0 Claude analysis pipeline, and prints a Rich table.
    Use 'scout scan' for the v2.0 pipeline.
    """
    setup_logging()
    asyncio.run(_scan_async(output_json, limit))


@cli.command("trade")
def trade() -> None:
    """Execute paper trades for active recommendations.

    Queries active recommendations from the DB, evaluates position sizing
    rules, and executes paper trades for those that pass.
    """
    setup_logging()
    from scout.cli.daily import _get_current_balance

    session = get_session()
    try:
        balance = _get_current_balance(session)
        config = RulesConfig()
        rules_engine = RulesEngine(config, balance)

        active_recs = (
            session.query(RecommendationRow).filter_by(status="active").all()
        )

        if not active_recs:
            click.echo("No active recommendations found.")
            return

        executor = PaperTradeExecutor(session, starting_balance=balance)
        rec_pairs: list[tuple[dict, int]] = []

        for rec_row in active_recs:
            rules_result = rules_engine.evaluate(
                edge=rec_row.edge,
                confidence=rec_row.confidence,
                market_price=rec_row.market_price,
                liquidity=0.0,  # liquidity not stored on RecommendationRow
                hours_to_expiry=24.0,  # default; precise check done during scan
                open_positions=0,
                ai_probability=int(rec_row.ai_probability),
            )
            if rules_result.passed and rules_result.position_size_usd > 0:
                rec_dict = {
                    "condition_id": rec_row.condition_id,
                    "side": rec_row.side,
                    "ai_probability": rec_row.ai_probability,
                    "market_price": rec_row.market_price,
                    "edge": rec_row.edge,
                    "confidence": rec_row.confidence,
                    "position_size_usd": rules_result.position_size_usd,
                }
                rec_pairs.append((rec_dict, rec_row.id))

        trades = executor.execute_trades(rec_pairs)
        new_balance = executor.get_balance()
        click.echo(f"{len(trades)} trades executed, balance: ${new_balance:.2f}")

    finally:
        session.close()


@cli.command("update-portfolio")
def update_portfolio() -> None:
    """Mark positions to market, check resolutions, and take a snapshot.

    Refreshes unrealized P&L for all open positions, checks for resolved
    markets and closes settled positions, then creates a portfolio snapshot.
    """
    setup_logging()
    positions_updated, markets_resolved = asyncio.run(_update_portfolio_async())
    click.echo(f"{positions_updated} positions updated, {markets_resolved} markets resolved")


@cli.command("run-daily")
def run_daily() -> None:
    """Run the full daily pipeline: scan, trade, update portfolio, notify.

    Executes all pipeline stages in sequence. Partial failures in earlier
    stages do not prevent later stages from running. Displays a Rich
    summary panel on completion.
    """
    setup_logging()
    from scout.cli.daily import run_daily_async
    from scout.cli.display import build_daily_summary

    stats = asyncio.run(run_daily_async())
    Console().print(build_daily_summary(stats))


@cli.command("reeval")
def reeval() -> None:
    """Re-evaluate open positions against fresh news.

    Runs the position re-evaluation agent, which queries all open positions,
    invokes Claude to assess each against recent news, and persists results.
    Sends Telegram alerts for material probability shifts (>10pp).

    This command is fully independent of run-daily — a failure here cannot
    affect the daily scan pipeline.
    """
    setup_logging()
    results = asyncio.run(_reeval_async())
    material = [r for r in results if r.material_change]
    click.echo(f"Re-evaluated {len(results)} positions, {len(material)} material changes")
    for r in material:
        click.echo(
            f"  {r.question}: {r.original_probability:.0f}% -> {r.new_probability}% "
            f"({r.probability_shift:+.0f}pp)"
        )


# ---------------------------------------------------------------------------
# Serve command: start the FastAPI server
# ---------------------------------------------------------------------------


@cli.command("paper-results")
def paper_results() -> None:
    """Display resolved paper trade P&L results.

    Shows all resolved (outcome-known) paper trades with a Rich table
    including P&L per trade, and a summary row with total P&L and win rate.
    """
    setup_logging()
    from rich.table import Table

    from scout.paper_trader import get_results_summary

    session = get_session()
    try:
        summary = get_results_summary(session)
    finally:
        session.close()

    console = Console()

    if not summary["trades"]:
        console.print("[dim]No resolved paper trades found.[/dim]")
        return

    table = Table(
        title="Paper Trade Results",
        show_header=True,
        header_style="bold cyan",
    )
    table.add_column("Market", max_width=40, no_wrap=False)
    table.add_column("Side", justify="center")
    table.add_column("Entry Price", justify="right")
    table.add_column("Fair Value", justify="right")
    table.add_column("Edge", justify="right")
    table.add_column("Outcome", justify="center")
    table.add_column("P&L", justify="right")

    for trade in summary["trades"]:
        pnl = trade["pnl"]
        pnl_color = "green" if pnl >= 0 else "red"
        pnl_sign = "+" if pnl >= 0 else ""
        edge_pct = trade["edge"] * 100
        edge_sign = "+" if edge_pct >= 0 else ""

        table.add_row(
            safe_text(trade["market_question"])[:40],
            trade["side"],
            f"{trade['market_price_at_signal']:.1%}",
            f"{trade['fair_value_phase1']:.1%}",
            f"{edge_sign}{edge_pct:.1f}pp",
            trade["actual_outcome"] or "—",
            f"[{pnl_color}]{pnl_sign}${pnl:.2f}[/{pnl_color}]",
        )

    try:
        console.print(table)
    except UnicodeEncodeError:
        logger.warning("Console encoding error printing paper trade results — results in log file")

    total_pnl = summary["total_pnl"]
    total_color = "green" if total_pnl >= 0 else "red"
    total_sign = "+" if total_pnl >= 0 else ""
    console.print(
        f"\nTotal P&L: [{total_color}]{total_sign}${total_pnl:.2f}[/{total_color}]  |  "
        f"Win Rate: {summary['win_rate']:.1%}  |  "
        f"Wins: {summary['wins']}  Losses: {summary['losses']}"
    )


@cli.command("paper-pending")
def paper_pending() -> None:
    """Display open (unresolved) paper trades.

    Shows all paper trades that have not yet resolved, including the
    entry price, fair value, edge, confidence, and resolution date.
    """
    setup_logging()
    from rich.table import Table

    from scout.paper_trader import get_pending_trades

    session = get_session()
    try:
        pending = get_pending_trades(session)
    finally:
        session.close()

    console = Console()

    if not pending:
        console.print("[dim]No pending paper trades found.[/dim]")
        return

    table = Table(
        title="Pending Paper Trades",
        show_header=True,
        header_style="bold cyan",
    )
    table.add_column("Market", max_width=40, no_wrap=False)
    table.add_column("Side", justify="center")
    table.add_column("Entry Price", justify="right")
    table.add_column("Fair Value", justify="right")
    table.add_column("Edge", justify="right")
    table.add_column("Confidence", justify="center")
    table.add_column("Resolution Date", justify="right")

    for row in pending:
        edge_pct = row.edge * 100
        edge_sign = "+" if edge_pct >= 0 else ""
        conf_color = (
            "green" if row.confidence == "HIGH"
            else "yellow" if row.confidence == "MEDIUM"
            else "red"
        )
        resolution_str = (
            row.resolution_date.strftime("%Y-%m-%d")
            if row.resolution_date is not None
            else "Unknown"
        )

        table.add_row(
            safe_text(row.market_question)[:40],
            row.side,
            f"{row.market_price_at_signal:.1%}",
            f"{row.fair_value_phase1:.1%}",
            f"{edge_sign}{edge_pct:.1f}pp",
            f"[{conf_color}]{row.confidence}[/{conf_color}]",
            resolution_str,
        )

    try:
        console.print(table)
    except UnicodeEncodeError:
        logger.warning("Console encoding error printing pending paper trades — results in log file")
    console.print(f"\n[dim]{len(pending)} open trade(s)[/dim]")


@cli.command("paper-resolve")
def paper_resolve() -> None:
    """Check Polymarket for resolved markets and update paper trade P&L.

    Queries the Gamma API for each pending paper trade and updates
    actual_outcome and P&L for any markets that have resolved.
    Active or missing markets are skipped gracefully.
    """
    setup_logging()

    session = get_session()
    console = Console()
    try:
        count = asyncio.run(_resolve_trades_async(session))
        if count == 0:
            console.print("[yellow]No trades resolved — all pending markets still active.[/yellow]")
        else:
            console.print(
                f"[green]Resolved {count} paper trade(s). Run 'scout paper-results' to see P&L.[/green]"
            )
    finally:
        session.close()


async def _resolve_trades_async(session) -> int:
    from scout.paper_trader import resolve_trades
    return await resolve_trades(session)


@cli.command("paper-mtm")
def paper_mtm() -> None:
    """Mark-to-market all open v2.0 paper trades.

    Fetches current CLOB prices, updates unrealized P&L, settles any
    resolved markets, and records a daily portfolio snapshot.
    """
    setup_logging()
    session = get_session()
    console = Console()
    try:
        result = asyncio.run(_run_mtm_async(session))
    finally:
        session.close()

    sign = "+" if result["unrealized_pnl"] >= 0 else ""
    console.print(
        f"[bold]MTM complete:[/bold] "
        f"{result['prices_updated']} price(s) updated, "
        f"{result['settled']} settled | "
        f"Balance: ${result['balance']:.2f} | "
        f"Unrealized P&L: {sign}${result['unrealized_pnl']:.2f} | "
        f"Win rate: {result['win_rate']:.1%}"
    )

    # Send Telegram digest if configured
    from scout.config import get_settings  # noqa: PLC0415
    settings = get_settings()
    if settings.telegram_bot_token and settings.telegram_chat_id:
        from scout.notifications.telegram import TelegramNotifier  # noqa: PLC0415
        notifier = TelegramNotifier(settings.telegram_bot_token, settings.telegram_chat_id)
        sent = asyncio.run(notifier.send_portfolio_digest(result))
        asyncio.run(notifier.close())
        if sent:
            console.print("[dim]Telegram digest sent.[/dim]")
        else:
            console.print("[yellow]Telegram send failed — check logs.[/yellow]")


async def _run_mtm_async(session) -> dict:
    from scout.paper_trader import run_mtm
    return await run_mtm(session)


def _compare_exit_pnl(session: Session) -> None:
    """Print avg P&L comparison: early-exit (news-driven) vs hold-to-resolution trades."""
    from rich.table import Table  # noqa: PLC0415
    from scout.db.models import PaperTradeLogRow  # noqa: PLC0415

    console = Console()

    # Early-exit trades: early_exit=True AND pnl IS NOT NULL
    early_exits = (
        session.query(PaperTradeLogRow)
        .filter(
            PaperTradeLogRow.early_exit.is_(True),
            PaperTradeLogRow.pnl.isnot(None),
        )
        .all()
    )

    # Hold-to-resolution trades: actual_outcome IS NOT NULL AND (early_exit IS NULL OR early_exit=False)
    hold_resolved = (
        session.query(PaperTradeLogRow)
        .filter(
            PaperTradeLogRow.actual_outcome.isnot(None),
            PaperTradeLogRow.pnl.isnot(None),
            (PaperTradeLogRow.early_exit.is_(None) | PaperTradeLogRow.early_exit.is_(False)),
        )
        .all()
    )

    def _stats(trades: list) -> dict:
        if not trades:
            return {"count": 0, "avg_pnl": 0.0, "wins": 0, "win_rate": 0.0}
        total = sum(t.pnl for t in trades)
        wins = sum(1 for t in trades if (t.pnl or 0) > 0)
        return {
            "count": len(trades),
            "avg_pnl": total / len(trades),
            "wins": wins,
            "win_rate": wins / len(trades),
        }

    ee_stats = _stats(early_exits)
    hr_stats = _stats(hold_resolved)

    table = Table(title="Early Exit vs Hold-to-Resolution P&L Comparison")
    table.add_column("Strategy", style="bold")
    table.add_column("Trades", justify="right")
    table.add_column("Avg P&L", justify="right")
    table.add_column("Win Rate", justify="right")
    table.add_row(
        "Early Exit (news)",
        str(ee_stats["count"]),
        f"${ee_stats['avg_pnl']:.2f}",
        f"{ee_stats['win_rate']:.1%}",
    )
    table.add_row(
        "Hold to Resolution",
        str(hr_stats["count"]),
        f"${hr_stats['avg_pnl']:.2f}",
        f"{hr_stats['win_rate']:.1%}",
    )
    console.print(table)


@cli.command("paper-digest")
@click.option(
    "--compare-exit",
    is_flag=True,
    default=False,
    help="Compare early-exit (news-driven) vs hold-to-resolution P&L side by side.",
)
def paper_digest(compare_exit: bool) -> None:
    """Print v2.0 paper portfolio summary to the console.

    Reads the latest portfolio snapshot and open trade count from the
    database. No network calls — instant read from local SQLite.
    Use --compare-exit to also show early-exit vs hold-to-resolution P&L comparison.
    """
    setup_logging()
    from scout.db.models import PortfolioSnapshotRow  # noqa: PLC0415
    from scout.paper_trader import get_pending_trades  # noqa: PLC0415

    session = get_session()
    console = Console()
    try:
        snapshot = (
            session.query(PortfolioSnapshotRow)
            .order_by(PortfolioSnapshotRow.snapshot_at.desc())
            .first()
        )
        open_count = len(get_pending_trades(session))

        if compare_exit:
            _compare_exit_pnl(session)
    finally:
        session.close()

    if snapshot is None:
        console.print("[yellow]No portfolio snapshot found. Run 'scout paper-mtm' first.[/yellow]")
        return

    sign_u = "+" if snapshot.unrealized_pnl >= 0 else ""
    sign_r = "+" if snapshot.realized_pnl >= 0 else ""
    sign_roi = "+" if snapshot.roi >= 0 else ""

    console.print("[bold cyan]v2.0 Paper Portfolio Summary[/bold cyan]")
    console.print(f"  Open trades   : {open_count}")
    console.print(f"  Balance       : ${snapshot.balance:.2f}")
    console.print(f"  Unrealized P&L: {sign_u}${snapshot.unrealized_pnl:.2f}")
    console.print(f"  Realized P&L  : {sign_r}${snapshot.realized_pnl:.2f}")
    console.print(f"  ROI           : {sign_roi}{snapshot.roi:.1%}")
    console.print(f"  Win rate      : {snapshot.win_rate:.1%}")
    console.print(f"  [dim]Snapshot at: {snapshot.snapshot_at.strftime('%Y-%m-%d %H:%M UTC')}[/dim]")


@cli.command("export-calibration")
@click.option("--json", "output_json", is_flag=True, default=False, help="Output raw JSON (default).")
def export_calibration(output_json: bool) -> None:
    """Export calibration data with Brier scores as JSON to stdout.

    Outputs per-category Brier scores, calibration buckets, and
    resolved prediction count. Used by the auto-tune agent.
    """
    setup_logging()
    session = get_session()
    try:
        tracker = CalibrationTracker(session)
        data = tracker.export_calibration_data()
        click.echo(json.dumps(data, indent=2, default=str))
    finally:
        session.close()


@cli.command("auto-tune")
def auto_tune() -> None:
    """Run the auto-tune agent to adjust prompts based on calibration data.

    Reads calibration data, analyzes prediction biases by category,
    writes correction factors, and updates the Tier 1 prompt with
    category-specific adjustments. Requires at least 10 resolved markets.

    This invokes the Claude Code CLI with the auto-tune task prompt.
    """
    setup_logging()
    import shutil
    import subprocess

    claude_bin = shutil.which("claude") or "claude"
    task_path = os.path.join(os.path.dirname(__file__), "..", "..", "prompts", "auto-tune-task.md")
    task_path = os.path.normpath(task_path)

    if not os.path.exists(task_path):
        click.echo(f"Error: task prompt not found at {task_path}", err=True)
        sys.exit(1)

    task_content = open(task_path, encoding="utf-8").read()

    click.echo("Running auto-tune agent...")
    result = subprocess.run(
        [claude_bin, "-p", "--dangerously-skip-permissions"],
        input=task_content,
        capture_output=True,
        text=True,
        encoding="utf-8",
        shell=(_IS_WINDOWS := platform.system() == "Windows"),
        timeout=300,
    )

    if result.stdout:
        click.echo(result.stdout)
    if result.returncode != 0:
        click.echo(f"Auto-tune agent exited with code {result.returncode}", err=True)
        if result.stderr:
            click.echo(result.stderr[:500], err=True)
        sys.exit(1)


@cli.command("serve")
@click.option("--host", default="127.0.0.1", show_default=True, help="Bind host address.")
@click.option("--port", default=8000, type=int, show_default=True, help="Bind port.")
def serve(host: str, port: int) -> None:
    """Start the FastAPI API server with uvicorn.

    Launches uvicorn on the specified host and port. The app is imported
    inside the function body to avoid circular imports at CLI startup.
    """
    setup_logging()
    from scout.api import app  # noqa: PLC0415

    uvicorn.run(app, host=host, port=port)


# ---------------------------------------------------------------------------
# Scheduler subgroup
# ---------------------------------------------------------------------------


@cli.group("scheduler")
def scheduler_group() -> None:
    """Manage the background scheduler daemon."""


@scheduler_group.command("start")
@click.option("-d", "--detach", is_flag=True, default=False, help="Run as background daemon.")
def scheduler_start(detach: bool) -> None:
    """Start the scheduler.

    By default runs in the foreground (blocking). Use -d/--detach to
    launch as a background daemon that survives terminal closure.
    """
    from scout.cli.scheduler import _setup_scheduler_logging, run_foreground, start_detached

    interval_hours = int(os.environ.get("SCOUT_RUN_INTERVAL", "6"))

    if detach:
        success, message = start_detached(interval_hours)
        click.echo(message)
        if not success:
            sys.exit(1)
    else:
        _setup_scheduler_logging()
        click.echo(f"Running every {interval_hours} hours. Press Ctrl+C to stop.")
        run_foreground(interval_hours)


@scheduler_group.command("stop")
def scheduler_stop() -> None:
    """Stop the background scheduler daemon."""
    from scout.cli.scheduler import stop_daemon

    success, message = stop_daemon()
    click.echo(message)
    if not success:
        sys.exit(1)


@scheduler_group.command("status")
def scheduler_status() -> None:
    """Report whether the scheduler daemon is running or stopped."""
    from scout.cli.scheduler import get_status

    click.echo(get_status())


# ---------------------------------------------------------------------------
# Telegram setup command
# ---------------------------------------------------------------------------


@cli.command("setup-telegram")
def setup_telegram() -> None:
    """Interactive wizard to configure Telegram bot notifications.

    Validates your bot token, auto-detects or prompts for your chat ID,
    sends a test message, and saves credentials to .env.
    """
    from scout.cli.telegram_setup import run_setup_wizard

    success = asyncio.run(run_setup_wizard())
    sys.exit(0 if success else 1)


@cli.command("news-check")
def news_check() -> None:
    """Check open paper trades for material news events."""
    asyncio.run(_news_check_async())


async def _news_check_async() -> None:
    """Fetch news for all open paper trades and render a materiality table."""
    from scout.news_checker import check_all_open_trades
    from rich.table import Table

    console = Console()

    with get_session() as session:
        from scout.paper_trader import get_pending_trades
        open_trades = get_pending_trades(session)
        if not open_trades:
            console.print("[yellow]No open trades — nothing to check.[/yellow]")
            return

        console.print(f"[bold]Checking news for {len(open_trades)} open trade(s)...[/bold]")
        results = await check_all_open_trades(session)

    # Render results table
    table = Table(title="News Check Results", show_lines=True)
    table.add_column("Market Question", max_width=50, no_wrap=False)
    table.add_column("Side", width=5)
    table.add_column("Verdict", width=14)
    table.add_column("Direction", width=10)
    table.add_column("Est. Shift", width=10)
    table.add_column("Summary", max_width=50, no_wrap=False)

    for r in results:
        verdict = "[bold red]MATERIAL[/bold red]" if r.is_material else "[green]not material[/green]"
        direction = r.direction or "—"
        shift = f"{r.estimated_shift_pp:.1f}pp" if r.is_material else "—"
        question = r.market_question[:80] + "..." if len(r.market_question) > 80 else r.market_question
        table.add_row(question, r.side, verdict, direction, shift, r.summary)

    console.print(table)

    material_count = sum(1 for r in results if r.is_material)
    if material_count:
        console.print(f"\n[bold red]{material_count} material event(s) detected.[/bold red]")
    else:
        console.print("\n[green]No material events detected.[/green]")


@cli.command("reeval-news")
@click.argument("market_id")
@click.option(
    "--dry-run",
    is_flag=True,
    default=False,
    help="Print result without executing action or sending Telegram alerts.",
)
def reeval_news(market_id: str, dry_run: bool) -> None:
    """Re-evaluate an open paper trade in light of recent material news.

    Fetches fresh news for MARKET_ID, runs a Bear/Bull mini-debate to
    synthesize an updated fair value, then executes ADD or EXIT if warranted.
    Use --dry-run to preview without DB writes or Telegram alerts.
    """
    asyncio.run(_reeval_news_async(market_id, dry_run=dry_run))


async def _reeval_news_async(market_id: str, dry_run: bool = False) -> None:
    """Run the full reeval-news pipeline for a single market ID."""
    from scout.news_reeval import reeval_on_news, execute_reeval_action  # noqa: PLC0415
    from scout.news_checker import check_news_for_trade  # noqa: PLC0415
    from scout.notifications.telegram import TelegramNotifier  # noqa: PLC0415
    from scout.db.models import PaperTradeLogRow  # noqa: PLC0415

    console = Console()

    with get_session() as session:
        # Find the open trade
        trade = (
            session.query(PaperTradeLogRow)
            .filter(
                PaperTradeLogRow.condition_id == market_id,
                PaperTradeLogRow.actual_outcome.is_(None),
            )
            .first()
        )
        if trade is None:
            console.print(f"[red]No open trade found for market_id: {market_id}[/red]")
            return

        console.print(f"[bold]Checking news for: {trade.market_question[:80]}...[/bold]")

        # Step 1: get fresh news check
        news_result = await check_news_for_trade(trade)
        if not news_result.is_material:
            console.print(
                f"[green]No material news detected "
                f"(shift: {news_result.estimated_shift_pp:.1f}pp). "
                f"Skipping re-evaluation.[/green]"
            )
            return

        console.print(f"[yellow]Material news: {news_result.summary}[/yellow]")
        console.print("[bold]Running Bear/Bull mini-debate...[/bold]")

        # Step 2: re-evaluate
        result = await reeval_on_news(trade, news_result.summary)

        # Display result
        action_color = {"ADD": "green", "EXIT": "red", "HOLD": "yellow"}.get(result.action, "white")
        console.print(f"\n[bold {action_color}]ACTION: {result.action}[/bold {action_color}]")
        console.print(f"  Original fair value: {result.original_fair_value * 100:.1f}%")
        console.print(f"  Updated fair value:  {result.updated_fair_value * 100:.1f}%")
        console.print(f"  Delta:               {result.delta_pp:+.1f}pp")
        console.print(f"  Reasoning: {result.reasoning}")
        if result.exit_reason:
            console.print(f"  Exit reason: {result.exit_reason}")

        if dry_run:
            console.print("\n[dim]--dry-run: no DB writes or Telegram alerts sent[/dim]")
            return

        # Step 3: execute action
        if result.action != "HOLD":
            await execute_reeval_action(result, session)
            session.commit()

            # Step 4: Telegram alert
            token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
            chat_id = os.environ.get("TELEGRAM_CHAT_ID", "")
            notifier = TelegramNotifier(token, chat_id)
            await notifier.send_news_action_alert(result)
            console.print("[bold]Action executed and Telegram alert sent.[/bold]")
        else:
            console.print("[dim]HOLD — no action taken.[/dim]")


@cli.command("news-daemon")
def news_daemon() -> None:
    """Run a blocking news-check daemon that fires every 15 minutes during 08:00-22:00."""
    from scout.news_daemon import run_daemon  # noqa: PLC0415

    run_daemon()


@cli.command("whale-check")
def whale_check() -> None:
    """Scan whale signals for all open paper trades."""
    asyncio.run(_whale_check_async())


async def _whale_check_async() -> None:
    """Fetch whale signals for all open paper trades and render a table."""
    from scout.whale_signals import get_whale_signal_for_trade  # noqa: PLC0415
    from scout.paper_trader import get_pending_trades  # noqa: PLC0415
    from rich.table import Table  # noqa: PLC0415

    console = Console()

    with get_session() as session:
        trades = get_pending_trades(session)

    if not trades:
        console.print("[yellow]No open trades — nothing to check.[/yellow]")
        return

    console.print(f"[bold]Checking whale signals for {len(trades)} open trade(s)...[/bold]")

    table = Table(title="Whale Signal Check", show_lines=True)
    table.add_column("Market Question", max_width=50, no_wrap=False)
    table.add_column("Side", width=5)
    table.add_column("Direction", width=10)
    table.add_column("YES Whales", width=11)
    table.add_column("NO Whales", width=10)
    table.add_column("Volume (USD)", width=13)
    table.add_column("Aligned?", width=9)

    for trade in trades:
        signal = await get_whale_signal_for_trade(trade.condition_id)
        aligned_str = "[green]YES[/green]" if signal.aligned else "[dim]no[/dim]"
        direction_color = {
            "YES": "[bold green]YES[/bold green]",
            "NO": "[bold red]NO[/bold red]",
        }.get(signal.direction or "", "[dim]none[/dim]")
        question = (
            trade.market_question[:80] + "..."
            if len(trade.market_question) > 80
            else trade.market_question
        )
        table.add_row(
            question,
            trade.side,
            direction_color,
            str(signal.yes_whale_count),
            str(signal.no_whale_count),
            f"${signal.total_volume_usd:,.0f}",
            aligned_str,
        )

    console.print(table)
