"""Analysis pipeline orchestrator: two-tier Claude analysis end-to-end.

Wires together all Phase 2 components:
  - ClaudeRunner for Tier 1 (Sonnet) scan and Tier 2 (Opus) deep analysis
  - calculate_edge for edge sizing
  - WhaleTracker for directional signals
  - compute_composite_score for composite ranking
  - RulesEngine for final pass/fail evaluation
  - bridge helpers for DB access (get_candidates_from_db, upsert_recommendations)
"""

from __future__ import annotations

import asyncio
import logging
import os

from sqlalchemy.orm import Session

from scout.analysis.claude_runner import ClaudeRunner
from scout.analysis.composite import compute_composite_score
from scout.analysis.edge import calculate_edge
from scout.analysis.rules import RulesEngine
from scout.analysis.whale import WhaleTracker
from scout.cli.bridge import get_candidates_from_db, upsert_recommendations
from scout.config import RulesConfig
from scout.db.engine import get_session
from scout.db.models import PositionRow

logger = logging.getLogger("scout.analysis.pipeline")


class AnalysisPipeline:
    """Orchestrates end-to-end two-tier analysis for a batch of candidates.

    Usage::

        config = RulesConfig()
        pipeline = AnalysisPipeline(config, balance=200.0, session=session)
        recommendations = await pipeline.run(candidates)
        await pipeline.close()
    """

    def __init__(
        self,
        config: RulesConfig,
        balance: float = 200.0,
        session: Session | None = None,
    ) -> None:
        """Initialise the pipeline.

        Args:
            config: RulesConfig with trading rule parameters.
            balance: Portfolio balance in USD for Kelly sizing.
            session: Optional SQLAlchemy Session for DB queries and persistence.
        """
        self.config = config
        self.balance = balance
        self.session = session

        # Internal components
        self._claude_runner = ClaudeRunner()
        self._whale_tracker = WhaleTracker()
        self._rules_engine = RulesEngine(config, balance)

        # Guard: max Tier 2 calls per run to prevent runaway Opus usage
        self._max_tier2_per_run = int(os.environ.get("SCOUT_MAX_TIER2", "5"))

        # Concurrency control for Tier 1 analysis (default 3, set to 1 for debug)
        self._max_parallel = int(os.environ.get("SCOUT_MAX_PARALLEL", "3"))

    async def _analyze_tier1(
        self, candidate: dict, semaphore: asyncio.Semaphore
    ) -> dict | None:
        """Run Tier 1 analysis for a single candidate under semaphore control.

        Returns:
            Dict with 'analyzed' entry and optional 'tier1' pass-through,
            or None if the invocation returned no result.
        """
        condition_id = candidate.get("condition_id", "?")

        async with semaphore:
            try:
                analysis = await self._claude_runner.run_tier1(candidate)
            except Exception as exc:  # noqa: BLE001
                logger.error("Tier 1 error for %s: %s", condition_id, exc)
                return None

        if analysis is None:
            logger.info("Skipped %s: Tier 1 invocation returned None", condition_id)
            return None

        edge = calculate_edge(analysis.probability, candidate["yes_price"])

        analyzed_entry = {
            "condition_id": condition_id,
            "question": candidate.get("question", ""),
            "yes_price": candidate.get("yes_price", 0.0),
            "edge": edge,
            "ai_probability": analysis.probability,
            "confidence": analysis.confidence,
            "recommended_side": analysis.recommended_side,
            "volume_24h": candidate.get("volume_24h", 0.0),
            "liquidity": candidate.get("liquidity", 0.0),
            "hours_to_expiry": candidate.get("hours_to_expiry", 0.0),
        }

        # Filter: LOW confidence
        if analysis.confidence == "LOW":
            logger.info("Skipped %s: Tier 1 LOW confidence (AI-04)", condition_id)
            return {"analyzed": analyzed_entry, "tier1": None}

        # Filter: insufficient edge
        if edge < self.config.min_edge:
            logger.info(
                "Skipped %s: Tier 1 no edge (edge=%.3f, min=%.3f)",
                condition_id,
                edge,
                self.config.min_edge,
            )
            return {"analyzed": analyzed_entry, "tier1": None}

        tier1_item = {
            **candidate,
            "tier1_analysis": analysis,
            "tier1_edge": edge,
        }
        return {"analyzed": analyzed_entry, "tier1": tier1_item}

    async def run(self, candidates: list[dict]) -> tuple[list[dict], list[dict]]:
        """Orchestrate the full two-tier analysis pipeline.

        Steps:
            1. Tier 1 (Sonnet) scan — all candidates
            2. Tier 2 (Opus) deep analysis — filtered subset (max _max_tier2_per_run)
            3. Whale signal fetch per remaining candidate
            4. Composite score computation
            5. Rules engine evaluation
            6. Format and return recommendations

        Args:
            candidates: List of candidate market dicts from get_candidates_from_db.

        Returns:
            Tuple of (recommendations, all_analyzed) where all_analyzed
            contains every market that got a Tier 1 result with its edge.
        """
        # ----------------------------------------------------------------
        # Step 1: Tier 1 scan (Sonnet) — concurrent with semaphore gate
        # ----------------------------------------------------------------
        semaphore = asyncio.Semaphore(self._max_parallel)
        tier1_tasks = [self._analyze_tier1(c, semaphore) for c in candidates]
        results = await asyncio.gather(*tier1_tasks, return_exceptions=True)

        tier1_results: list[dict] = []
        all_analyzed: list[dict] = []
        for r in results:
            if isinstance(r, Exception):
                logger.error("Tier 1 task exception: %s", r)
                continue
            if r is None:
                continue
            all_analyzed.append(r["analyzed"])
            if r["tier1"] is not None:
                tier1_results.append(r["tier1"])

        logger.info(
            "Tier 1: %d/%d candidates passed confidence+edge filter (max_parallel=%d)",
            len(tier1_results),
            len(candidates),
            self._max_parallel,
        )

        # ----------------------------------------------------------------
        # Step 2: Tier 2 deep analysis (Opus) — independent, price-blind
        # ----------------------------------------------------------------
        tier2_results: list[dict] = []
        tier2_count = 0

        for item in tier1_results:
            condition_id = item.get("condition_id", "?")

            if tier2_count >= self._max_tier2_per_run:
                logger.info(
                    "Tier 2 limit reached (%d); skipping %s and remaining candidates",
                    self._max_tier2_per_run,
                    condition_id,
                )
                break

            # Pre-check: would Tier 1 probability alone produce a viable Kelly size?
            if not self._rules_engine.kelly_feasible(
                ai_probability_pct=item["tier1_analysis"].probability,
                market_price=item["yes_price"],
            ):
                logger.info(
                    "Skipped %s: Tier 1 prob %d%% at price %.3f infeasible for Kelly sizing",
                    condition_id,
                    item["tier1_analysis"].probability,
                    item["yes_price"],
                )
                continue

            tier2_analysis = await self._claude_runner.run_tier2(item)
            tier2_count += 1

            if tier2_analysis is None:
                logger.info(
                    "Skipped %s: Tier 2 invocation returned None", condition_id
                )
                continue

            if tier2_analysis.confidence == "LOW":
                logger.info(
                    "Skipped %s: Tier 2 LOW confidence (AI-04)", condition_id
                )
                continue

            tier1_analysis = item["tier1_analysis"]

            # Average the two independent probability estimates
            avg_prob = (tier1_analysis.probability + tier2_analysis.probability) // 2

            # Recalculate edge using averaged probability
            avg_edge = calculate_edge(avg_prob, item["yes_price"])

            # Use the higher confidence tier for the final recommendation
            confidence_rank = {"HIGH": 2, "MEDIUM": 1, "LOW": 0}
            final_confidence = (
                tier1_analysis.confidence
                if confidence_rank.get(tier1_analysis.confidence, 0)
                >= confidence_rank.get(tier2_analysis.confidence, 0)
                else tier2_analysis.confidence
            )

            tier2_results.append(
                {
                    **item,
                    "tier2_analysis": tier2_analysis,
                    "avg_probability": avg_prob,
                    "avg_edge": avg_edge,
                    "final_confidence": final_confidence,
                    # Tier 2 reasoning is more thorough — use it for the recommendation
                    "final_reasoning": tier2_analysis.reasoning,
                    "final_recommended_side": tier2_analysis.recommended_side,
                }
            )

        logger.info(
            "Tier 2: %d/%d candidates passed deep analysis",
            len(tier2_results),
            len(tier1_results),
        )

        # ----------------------------------------------------------------
        # Step 3: Whale signal
        # ----------------------------------------------------------------
        for item in tier2_results:
            condition_id = item["condition_id"]
            try:
                whale_signal = await self._whale_tracker.get_signal(
                    condition_id, self.session
                )
                item["whale_signal"] = whale_signal
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Whale signal fetch failed for %s: %s — proceeding without",
                    condition_id,
                    exc,
                )
                item["whale_signal"] = None

        # ----------------------------------------------------------------
        # Step 4: Composite score
        # ----------------------------------------------------------------
        short_term_days = 30
        for item in tier2_results:
            score = compute_composite_score(
                edge=item["avg_edge"],
                confidence=item["final_confidence"],
                whale_signal=item.get("whale_signal"),
                recommended_side=item.get("final_recommended_side"),
            )
            # Boost short-term markets (<30 days to expiry) for faster calibration
            hours_to_expiry = item.get("hours_to_expiry", 0.0)
            if 0 < hours_to_expiry < short_term_days * 24:
                boosted_total = score.total * self.config.short_term_boost
                score = type(score)(
                    edge_component=score.edge_component,
                    confidence_component=score.confidence_component,
                    whale_component=score.whale_component,
                    total=boosted_total,
                )
                logger.info(
                    "Short-term boost applied to %s: %.3f -> %.3f (expires in %.0fh)",
                    item["condition_id"],
                    boosted_total / self.config.short_term_boost,
                    boosted_total,
                    hours_to_expiry,
                )
            item["composite_score"] = score

        # ----------------------------------------------------------------
        # Step 5: Rules evaluation
        # ----------------------------------------------------------------
        recommendations: list[dict] = []

        # Count open positions from DB if session is available
        open_positions = 0
        if self.session is not None:
            try:
                open_positions = (
                    self.session.query(PositionRow)
                    .filter_by(status="open")
                    .count()
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning("Could not count open positions: %s", exc)

        for item in tier2_results:
            condition_id = item["condition_id"]
            rules_result = self._rules_engine.evaluate(
                edge=item["avg_edge"],
                confidence=item["final_confidence"],
                market_price=item["yes_price"],
                liquidity=item.get("liquidity", 0.0),
                hours_to_expiry=item.get("hours_to_expiry", 0.0),
                open_positions=open_positions,
                ai_probability=item["avg_probability"],
            )

            if not rules_result.passed:
                logger.info(
                    "Skipped %s: rules failed: %s", condition_id, rules_result.failures
                )
                continue

            # Filter SKIP — not a tradeable signal
            final_side = item["final_recommended_side"]
            if final_side.upper() == "SKIP":
                logger.info("Skipped %s: recommended_side is SKIP", condition_id)
                continue

            # ----------------------------------------------------------------
            # Step 6: Format recommendation
            # ----------------------------------------------------------------
            rec = {
                "condition_id": condition_id,
                "side": item["final_recommended_side"],
                "ai_probability": item["avg_probability"],
                "market_price": item["yes_price"],
                "edge": item["avg_edge"],
                "confidence": item["final_confidence"],
                "reasoning": item["final_reasoning"],
                "composite_score": item["composite_score"].total,
                "position_size_usd": rules_result.position_size_usd,
            }
            recommendations.append(rec)

        # Log token usage summary
        try:
            usage = self._claude_runner.get_usage_summary()
            if isinstance(usage, dict) and usage.get("total_calls", 0) > 0:
                logger.info(
                    "Token usage: %d calls, %d input/%d output tokens, $%.4f",
                    usage["total_calls"],
                    usage["total_input_tokens"],
                    usage["total_output_tokens"],
                    usage["total_cost_usd"],
                )
            self._usage_summary = usage if isinstance(usage, dict) else {}
        except (TypeError, AttributeError):
            self._usage_summary = {}

        logger.info(
            "Pipeline complete: %d recommendations from %d initial candidates",
            len(recommendations),
            len(candidates),
        )
        return recommendations, all_analyzed

    def get_usage_summary(self) -> dict:
        """Return token usage summary from the last run."""
        return getattr(self, "_usage_summary", self._claude_runner.get_usage_summary())

    async def close(self) -> None:
        """Close the whale tracker HTTP client."""
        await self._whale_tracker.close()


# ---------------------------------------------------------------------------
# Convenience entry point for Phase 4 CLI
# ---------------------------------------------------------------------------


async def run_analysis(
    config: RulesConfig | None = None,
    balance: float = 200.0,
) -> tuple[list[dict], list[dict], dict]:
    """Run the full analysis pipeline and persist recommendations to DB.

    This is the single entry point the Phase 4 CLI scheduler will call.
    It imports and reuses helper functions from scout.cli.bridge so all
    DB logic lives in one place.

    Args:
        config: RulesConfig instance. Defaults to RulesConfig() with
            environment variable overrides.
        balance: Portfolio balance in USD for Kelly sizing.

    Returns:
        Tuple of (recommendations, all_analyzed, usage_summary) where
        all_analyzed contains every market that got a Tier 1 result
        and usage_summary has token/cost breakdowns.
    """
    if config is None:
        config = RulesConfig()

    session = get_session()
    pipeline = AnalysisPipeline(config=config, balance=balance, session=session)

    try:
        candidates = get_candidates_from_db(session)
        logger.info("Fetched %d candidates from DB", len(candidates))

        recommendations, all_analyzed = await pipeline.run(candidates)

        if recommendations:
            count = upsert_recommendations(session, recommendations)
            logger.info("Upserted %d recommendation(s)", count)

        usage = pipeline.get_usage_summary()
        return recommendations, all_analyzed, usage
    finally:
        await pipeline.close()
        session.close()
