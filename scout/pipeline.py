"""v2.0 end-to-end pipeline orchestration for Polymarket Scout.

Provides two user-facing workflows:
  - analyze_market(url_or_id): Deep single-market analysis through all v2.0 modules.
  - scan_markets(phase1_only, top_n): Batch screening with optional Opus debate.

Pipeline stages:
  fetch_market_data → run_structural_filters → generate_context_report →
  compute_fair_value → run_debate (skip if phase1_only or filter fail)

Usage:
    from scout.pipeline import analyze_market, scan_markets
    report = await analyze_market("https://polymarket.com/event/...")
    reports = await scan_markets(phase1_only=True)
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from dataclasses import dataclass

from scout.clients.gamma import GammaClient
from scout.context_engine import ContextReport, generate_context_report
from scout.debate import DebateResult, run_debate
from scout.domain_registry import get_domain_profile
from scout.fair_value import FairValueResult, compute_fair_value
from scout.filters import POLITICS_CATEGORIES, FilterResult, run_structural_filters
from scout.market_data import MarketData, fetch_market_data

logger = logging.getLogger("scout.pipeline")


# ---------------------------------------------------------------------------
# AnalysisReport dataclass
# ---------------------------------------------------------------------------


@dataclass
class AnalysisReport:
    """Full analysis report for a single Polymarket market.

    Fields:
        market_data: Structured market data fetched from Gamma + CLOB.
        filter_result: Structural filter outcome. If passed=False, downstream
            fields (context, fv_result, debate_result) are all None.
        context: ContextReport from Claude Sonnet web search aggregation.
            None if market failed structural filters.
        fv_result: Fair value computation result.
            None if market failed structural filters.
        debate_result: Full adversarial debate result from Bear/Bull/Calibrator.
            None if market failed filters, phase1_only=True, or edge_sufficient=False.
        total_cost_usd: Total LLM API cost for this market (context + debate).
            0.0 if no LLM calls were made (filter fail or phase1_only).
    """

    market_data: MarketData
    filter_result: FilterResult
    context: ContextReport | None
    fv_result: FairValueResult | None
    debate_result: DebateResult | None
    total_cost_usd: float


# ---------------------------------------------------------------------------
# analyze_market
# ---------------------------------------------------------------------------


async def analyze_market(url_or_id: str) -> AnalysisReport:
    """Run the full v2.0 analysis pipeline on a single market.

    Stages:
        1. fetch_market_data — resolve URL/condition_id to MarketData
        2. run_structural_filters — check price band, liquidity, horizon, category
        3. If fail: return early with context/fv/debate = None
        4. generate_context_report — Claude Sonnet web search aggregation
        5. compute_fair_value — base rate + LLM adjustment
        6. run_debate — Bear/Bull/Calibrator adversarial Opus debate
        7. Return full AnalysisReport

    Args:
        url_or_id: Polymarket URL or raw condition_id.

    Returns:
        AnalysisReport with all fields populated (or None for stages skipped).
    """
    logger.info("analyze_market: starting pipeline for %s", url_or_id)

    # Stage 1: Fetch market data
    market = await fetch_market_data(url_or_id)
    logger.info("analyze_market: fetched market %s", market.condition_id)

    # Stage 2: Structural filters
    filter_result = run_structural_filters(market)

    if not filter_result.passed:
        logger.info(
            "analyze_market: market %s failed filters (%d reasons) — short-circuit",
            market.condition_id,
            len(filter_result.rejection_reasons),
        )
        return AnalysisReport(
            market_data=market,
            filter_result=filter_result,
            context=None,
            fv_result=None,
            debate_result=None,
            total_cost_usd=0.0,
        )

    # Stage 3: Resolve domain profile by market category (WIRE-03)
    profile = get_domain_profile(market.category or "")
    logger.debug(
        "analyze_market: resolved domain profile '%s' for category '%s'",
        profile.name,
        market.category,
    )

    # Stage 4: Context aggregation (Claude Sonnet)
    logger.info("analyze_market: generating context for %s", market.condition_id)
    context = await generate_context_report(market, domain_profile=profile)

    # Stage 5: Fair value computation
    fv_result = compute_fair_value(
        market.market_price,
        llm_adjustment=context.llm_adjustment,
        market_question=market.question,
        category=market.category,   # CALS-03: use category-specific base rate
    )
    logger.info(
        "analyze_market: fair_value=%.3f edge=%.3f edge_sufficient=%s",
        fv_result.fair_value,
        fv_result.edge,
        fv_result.edge_sufficient,
    )

    # Stage 6: Adversarial debate (Opus × 3)
    logger.info("analyze_market: running debate for %s", market.condition_id)
    debate_result = await run_debate(market, context=context, fv_result=fv_result, domain_profile=profile)

    total_cost = debate_result.total_cost_usd
    logger.info(
        "analyze_market: complete for %s — cost=$%.4f recommendation=%s",
        market.condition_id,
        total_cost,
        debate_result.recommendation,
    )

    return AnalysisReport(
        market_data=market,
        filter_result=filter_result,
        context=context,
        fv_result=fv_result,
        debate_result=debate_result,
        total_cost_usd=total_cost,
    )


# ---------------------------------------------------------------------------
# scan_markets
# ---------------------------------------------------------------------------


async def scan_markets(
    phase1_only: bool = False,
    top_n: int = 10,
    dry_run: bool = False,
) -> list[AnalysisReport]:
    """Scan all active Polymarket markets through the v2.0 pipeline.

    Stages:
        1. GammaClient.fetch_active_markets — get all active markets
        2. For each market: fetch_market_data + structural filters (cheap, no LLM)
        3. If phase1_only: return all reports sorted by liquidity
        4. Rank filter-passing markets by liquidity, select top_n
        5. Run context+fair_value on top_n only (Sonnet CLI — ~90s each)
        6. Run debate on edge-sufficient markets from the top_n set (Opus × 3)
        7. For BUY signals, send Telegram alert + log paper trade

    Args:
        phase1_only: If True, skip all LLM calls (structural filters only).
        top_n: Number of top markets (by liquidity) to deep-analyze with
            context+fv+debate. Default 5. Ignored if phase1_only=True.
        dry_run: If True, suppress Telegram notifications (log intent only).

    Returns:
        List of AnalysisReport. Only top_n markets have context/fv populated.
        Markets that fail filters have context/fv/debate = None.
    """
    gamma = GammaClient()
    try:
        return await _scan_markets_impl(gamma, phase1_only=phase1_only, top_n=top_n, dry_run=dry_run)
    finally:
        await gamma.close()


async def _scan_markets_impl(
    gamma: GammaClient,
    phase1_only: bool,
    top_n: int,
    dry_run: bool = False,
) -> list[AnalysisReport]:
    """Internal scan implementation using a provided GammaClient.

    Separated from scan_markets() for testability — tests can inject a
    mock GammaClient directly via the GammaClient constructor patch.
    """
    import os

    from scout.base_rates import reconstruct_horizon_prices, snapshot_active_markets
    from scout.notifications.telegram import TelegramNotifier

    scan_run_id = str(uuid.uuid4())

    # Snapshot active market prices for future calibration (non-fatal)
    try:
        snapshot_count = await snapshot_active_markets(max_pages=50)
        if snapshot_count > 0:
            logger.info("scan_markets: snapshotted %d active market prices", snapshot_count)
        # Reconstruct horizon prices for any newly-resolved markets
        reconstructed = reconstruct_horizon_prices()
        if reconstructed > 0:
            logger.info("scan_markets: reconstructed horizons for %d markets", reconstructed)
    except Exception:  # noqa: BLE001
        logger.warning("scan_markets: price snapshot failed — continuing scan")

    # Create Telegram notifier once at scan start (non-fatal if unconfigured)
    _tg_token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    _tg_chat = os.environ.get("TELEGRAM_CHAT_ID", "")
    notifier = TelegramNotifier(token=_tg_token, chat_id=_tg_chat)

    logger.info("scan_markets: fetching active markets via events endpoint (phase1_only=%s)", phase1_only)
    gamma_markets = await gamma.fetch_active_markets_via_events(max_pages=50)
    logger.info("scan_markets: got %d raw markets from Gamma events endpoint (max_pages=50)", len(gamma_markets))

    # Diagnostic: log markets that have category=None from the events endpoint itself
    _none_cat_examples = [gm for gm in gamma_markets if gm.category is None][:5]
    if _none_cat_examples:
        logger.warning(
            "scan_markets: %d markets have category=None from events endpoint. Examples: %s",
            sum(1 for gm in gamma_markets if gm.category is None),
            [(gm.condition_id, gm.question[:50]) for gm in _none_cat_examples],
        )

    reports: list[AnalysisReport] = []

    # Filter rejection counters — incremented per reason, logged after loop
    _rej_category = 0
    _rej_liquidity = 0
    _rej_probability_band = 0
    _rej_time_horizon = 0  # covers both too-soon and too-far and no-date cases
    _rej_markets = 0       # total markets with at least one rejection reason
    _rej_duplicate = 0     # condition_ids seen more than once
    _rej_early_category = 0  # category-first rejection before fetch_market_data

    # Pre-compute lowercase allowed set once for O(1) early category check
    _allowed_lower = {c.lower() for c in POLITICS_CATEGORIES}

    # ---------------------------------------------------------------------------
    # Pass 1: collect fetch candidates (cheap — dedup + early category only)
    # ---------------------------------------------------------------------------
    seen_ids: set[str] = set()
    fetch_candidates = []  # list of GammaMarket objects that need fetch_market_data

    for gm in gamma_markets:
        condition_id = gm.condition_id

        if condition_id in seen_ids:
            logger.debug("scan_markets: duplicate condition_id %s — skipping", condition_id)
            _rej_duplicate += 1
            continue
        seen_ids.add(condition_id)

        if gm.category is None or gm.category.lower() not in _allowed_lower:
            logger.debug(
                "scan_markets: skipping %s — category '%s' not in politics set",
                condition_id,
                gm.category,
            )
            _rej_early_category += 1
            continue

        fetch_candidates.append(gm)

    logger.info(
        "scan_markets: %d politics candidates to fetch (skipped duplicate=%d, early_category=%d)",
        len(fetch_candidates),
        _rej_duplicate,
        _rej_early_category,
    )

    # ---------------------------------------------------------------------------
    # Pass 2: concurrent fetch_market_data with semaphore (Gamma + CLOB per market)
    # ---------------------------------------------------------------------------
    _FETCH_CONCURRENCY = 15
    _fetch_sem = asyncio.Semaphore(_FETCH_CONCURRENCY)

    async def _fetch_one(gm):  # type: ignore[no-untyped-def]
        """Fetch market data for one candidate under the shared semaphore."""
        async with _fetch_sem:
            try:
                return gm, await fetch_market_data(gm.condition_id)
            except Exception:
                logger.warning(
                    "scan_markets: failed to fetch market %s — skipping",
                    gm.condition_id,
                )
                return gm, None

    fetch_results = await asyncio.gather(*[_fetch_one(gm) for gm in fetch_candidates])

    # ---------------------------------------------------------------------------
    # Pass 3: structural filters (serial — pure CPU, no I/O)
    # ---------------------------------------------------------------------------
    for gm, market in fetch_results:
        if market is None:
            continue

        condition_id = gm.condition_id

        # Preserve category from events endpoint — fetch_market_data re-fetches
        # via /markets which has no tag data, losing the category extracted
        # from /events by fetch_active_markets_via_events().
        if market.category is None and gm.category is not None:
            market.category = gm.category

        if market.category is None:
            logger.warning(
                "scan_markets: market %s (%s) has category=None even after events passthrough",
                condition_id, market.question[:60],
            )

        filter_result = run_structural_filters(market)

        if not filter_result.passed:
            logger.debug(
                "scan_markets: market %s filtered out (%d reasons)",
                condition_id,
                len(filter_result.rejection_reasons),
            )
            reports.append(AnalysisReport(
                market_data=market,
                filter_result=filter_result,
                context=None,
                fv_result=None,
                debate_result=None,
                total_cost_usd=0.0,
            ))
            _rej_markets += 1
            for reason in filter_result.rejection_reasons:
                if "not in allowed" in reason:
                    _rej_category += 1
                if "Liquidity" in reason:
                    _rej_liquidity += 1
                if "probability band" in reason:
                    _rej_probability_band += 1
                if "below" in reason or "exceeds" in reason or "No resolution date" in reason:
                    _rej_time_horizon += 1
            continue

        # Structural filter passed — add to reports (context/fv/debate filled later)
        reports.append(AnalysisReport(
            market_data=market,
            filter_result=filter_result,
            context=None,
            fv_result=None,
            debate_result=None,
            total_cost_usd=0.0,
        ))

    _total_fetched = len(gamma_markets)
    _passed = sum(1 for r in reports if r.filter_result.passed)
    logger.info(
        "scan_markets: filter breakdown — fetched=%d, passed=%d, "
        "duplicate=%d, early_category=%d, rejected=%d "
        "(category=%d, liquidity=%d, probability_band=%d, time_horizon=%d)",
        _total_fetched,
        _passed,
        _rej_duplicate,
        _rej_early_category,
        _rej_markets,
        _rej_category,
        _rej_liquidity,
        _rej_probability_band,
        _rej_time_horizon,
    )

    if phase1_only:
        # Sort by liquidity descending for phase1 display
        reports.sort(
            key=lambda r: r.market_data.liquidity if r.filter_result.passed else -1.0,
            reverse=True,
        )
        logger.info(
            "scan_markets: phase1_only=True — returning %d reports, no LLM calls",
            len(reports),
        )
        return reports

    # Phase 2: select top_n filter-passing markets for deep analysis
    # Rank by liquidity (available without LLM) — highest liquidity = most tradeable
    passed_reports = [r for r in reports if r.filter_result.passed]
    passed_reports.sort(key=lambda r: r.market_data.liquidity, reverse=True)
    deep_candidates = passed_reports[:top_n]

    logger.info(
        "scan_markets: running context+fv on %d/%d passed markets (top_n=%d, ranked by liquidity)",
        len(deep_candidates),
        len(passed_reports),
        top_n,
    )

    # Run context + fair value on top_n candidates only (Sonnet — ~90s each)
    for report in deep_candidates:
        try:
            context = await generate_context_report(report.market_data)
            fv_result = compute_fair_value(
                report.market_data.market_price,
                llm_adjustment=context.llm_adjustment,
                market_question=report.market_data.question,
                category=report.market_data.category,   # CALS-03
            )
            report.context = context
            report.fv_result = fv_result
        except Exception:
            logger.exception(
                "scan_markets: context/fv failed for %s — skipping debate",
                report.market_data.condition_id,
            )

    # Sort deep-analyzed reports by abs(edge) descending for debate selection
    reports.sort(
        key=lambda r: abs(r.fv_result.edge) if r.fv_result is not None else -1.0,
        reverse=True,
    )

    # Phase 3: debate edge-sufficient markets from the deep-analyzed set
    debate_candidates = [
        r for r in reports
        if r.fv_result is not None and r.fv_result.edge_sufficient
    ]

    logger.info(
        "scan_markets: running debate on %d edge-sufficient markets",
        len(debate_candidates),
    )

    for report in debate_candidates:
        try:
            debate_result = await run_debate(
                report.market_data,
                context=report.context,
                fv_result=report.fv_result,
            )
            report.debate_result = debate_result
            report.total_cost_usd = debate_result.total_cost_usd
            logger.info(
                "scan_markets: debated %s — %s (cost=$%.4f)",
                report.market_data.condition_id,
                debate_result.recommendation,
                debate_result.total_cost_usd,
            )

            # Log token usage to DB (non-fatal)
            try:
                from scout.db.engine import get_session as _get_tu_session  # noqa: PLC0415
                from scout.db.queries import log_token_usage  # noqa: PLC0415

                tu_session = _get_tu_session()
                try:
                    log_token_usage(
                        session=tu_session,
                        run_id=scan_run_id,
                        pipeline="v2",
                        agents=[
                            ("bear", debate_result.bear_usage.input_tokens, debate_result.bear_usage.output_tokens),
                            ("bull", debate_result.bull_usage.input_tokens, debate_result.bull_usage.output_tokens),
                            ("calibrator", debate_result.calibrator_usage.input_tokens, debate_result.calibrator_usage.output_tokens),
                        ],
                        markets_analyzed=len(debate_candidates),
                    )
                    tu_session.commit()
                    logger.debug("Token usage logged for run %s", scan_run_id)
                finally:
                    tu_session.close()
            except Exception as tu_exc:  # noqa: BLE001
                logger.warning("Token usage logging failed: %s", tu_exc)

            # Send Telegram alert for BUY signals (non-fatal)
            if debate_result.recommendation in ("BUY_YES", "BUY_NO"):
                q_short = report.market_data.question[:50]
                if dry_run:
                    logger.info("DRY RUN: would send Telegram alert for %s", q_short)
                else:
                    try:
                        await notifier.send_v2_signal(report)
                        logger.info("Sent Telegram alert for %s", q_short)
                    except Exception as tg_exc:  # noqa: BLE001
                        logger.warning("Telegram alert failed for %s: %s", q_short, tg_exc)

                # Auto-log paper trade for BUY signals (TRADE-01, non-fatal)
                try:
                    from scout.db.engine import get_session as _get_pt_session  # noqa: PLC0415
                    from scout.paper_trader import log_buy_signal  # noqa: PLC0415

                    pt_session = _get_pt_session()
                    try:
                        row = log_buy_signal(pt_session, report)
                        if row is not None:
                            pt_session.commit()
                            logger.info("Paper trade logged for %s", q_short)
                    finally:
                        pt_session.close()
                except Exception as pt_exc:  # noqa: BLE001
                    logger.warning("Paper trade logging failed for %s: %s", q_short, pt_exc)

        except Exception:
            logger.warning(
                "scan_markets: debate failed for %s",
                report.market_data.condition_id,
            )

    try:
        await notifier.close()
    except Exception:  # noqa: BLE001
        pass

    return reports
