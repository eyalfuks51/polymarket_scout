---
phase: 02-analysis-pipeline
plan: "03"
subsystem: analysis
tags: [claude-cli, subprocess, asyncio, run_in_executor, two-tier, pipeline, price-blind, json-schema]

# Dependency graph
requires:
  - phase: 02-analysis-pipeline/02-01
    provides: calculate_edge, RulesEngine, RulesResult, get_candidates_from_db, upsert_recommendations
  - phase: 02-analysis-pipeline/02-02
    provides: WhaleTracker, WhaleSignal, compute_composite_score, CompositeScore

provides:
  - ClaudeRunner: async claude CLI subprocess wrapper with run_in_executor (non-blocking)
  - ClaudeAnalysis dataclass: probability, confidence, reasoning, risks, recommended_side
  - JSON_SCHEMA: Claude --json-schema argument dict enforcing structured output
  - render_prompt: template renderer with price sanitization to prevent anchoring bias
  - prompts/tier1_scan.md: Sonnet scan prompt template (price-blind, AI-01)
  - prompts/tier2_deep.md: Opus deep analysis prompt template (price-blind, AI-01)
  - AnalysisPipeline: end-to-end two-tier orchestrator (Sonnet -> filter -> Opus -> rules -> recs)
  - run_analysis(): single entry point for Phase 4 CLI scheduler

affects: [03-paper-trading, 04-scheduler, 05-telegram, 06-fastapi]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "asyncio.run_in_executor offloads blocking subprocess.run to thread pool (no event loop freeze)"
    - "Claude JSON schema enforced via --json-schema flag; structured_output key extracted from response"
    - "Price sanitization via regex window: decimal numbers near price/trading context words redacted"
    - "Two-tier independence: Tier 2 receives identical price-blind prompt, no Tier 1 reasoning shared"
    - "max_tier2_per_run guard (SCOUT_MAX_TIER2 env var) prevents runaway Opus API usage"
    - "Average probability from two independent tiers; edge recalculated from average"

key-files:
  created:
    - scout/analysis/claude_runner.py
    - scout/analysis/pipeline.py
    - prompts/tier1_scan.md
    - prompts/tier2_deep.md
    - tests/test_claude_runner.py
    - tests/test_pipeline.py
  modified: []

key-decisions:
  - "Claude runner uses asyncio.run_in_executor to offload subprocess.run to thread pool, preventing event loop blocking during 60-180s Claude invocations"
  - "Price sanitization uses a 100-char context window around decimal numbers to detect proximity to price/trading keywords, preventing anchoring bias (AI-01)"
  - "Tier 2 receives the same price-blind prompt independently — no Sonnet reasoning is shared, ensuring independent probability estimates"
  - "avg_probability uses integer division (//) to keep int type consistent with RulesEngine.evaluate ai_probability parameter"
  - "max_tier2_per_run defaults to 5 (SCOUT_MAX_TIER2 env var) to bound Opus API costs per run"
  - "final_confidence picks the higher of the two tier confidence levels for the recommendation"
  - "Tier 2 reasoning used in final recommendation as it is more thorough (deep analysis)"

patterns-established:
  - "ClaudeRunner is fully injectable (mocked in tests) — no subprocess calls during test suite"
  - "Pipeline components are all AsyncMock-able (no real network or subprocess in tests)"
  - "run_analysis() is the single entry point — reuses bridge helpers, does not reimplement DB logic"

requirements-completed: [AI-01, AI-02, AI-04, AI-05]

# Metrics
duration: 18min
completed: 2026-03-28
---

# Phase 2 Plan 03: Claude Runner and Analysis Pipeline Summary

**Async claude CLI wrapper with run_in_executor (non-blocking) and full two-tier pipeline (Sonnet scan -> filter -> Opus deep) with price-blind prompts, edge/confidence/whale/rules filtering, and 33 tests**

## Performance

- **Duration:** ~18 min
- **Started:** 2026-03-28T21:44:22Z
- **Completed:** 2026-03-28T22:02:00Z
- **Tasks:** 2
- **Files modified:** 6

## Accomplishments

- ClaudeRunner wraps `claude -p` via `asyncio.run_in_executor` so the event loop is never blocked during Claude's 60-180s invocations; price-like decimals near trading context words are redacted before sending to prevent anchoring bias
- Two prompt templates (tier1_scan.md for Sonnet, tier2_deep.md for Opus) are price-blind: no market price, volume, or liquidity information is included
- AnalysisPipeline orchestrates six steps: Tier 1 scan, Tier 2 deep (max 5/run), whale signal, composite score, rules evaluation, and recommendation formatting; LOW confidence and no-edge markets are eliminated before Tier 2 runs
- run_analysis() is the single entry point for Phase 4, reusing get_candidates_from_db and upsert_recommendations from scout.cli.bridge with no DB logic duplication

## Task Commits

Each task was committed atomically:

1. **Task 1: Claude runner and prompt templates** - `6bed063` (feat)
2. **Task 2: Analysis pipeline orchestrator** - `6af03e4` (feat)

**Plan metadata:** TBD (docs: complete plan)

## Files Created/Modified

- `scout/analysis/claude_runner.py` - ClaudeAnalysis dataclass, JSON_SCHEMA, ClaudeRunner with render_prompt and async invoke/run_tier1/run_tier2
- `scout/analysis/pipeline.py` - AnalysisPipeline class and run_analysis() convenience function
- `prompts/tier1_scan.md` - Sonnet price-blind scan prompt template
- `prompts/tier2_deep.md` - Opus price-blind deep analysis prompt template
- `tests/test_claude_runner.py` - 23 unit tests: construction, render_prompt sanitization, async checks, invoke success/error paths, model selection, JSON schema structure
- `tests/test_pipeline.py` - 10 integration tests: happy path, Tier 1 filtering (LOW confidence, no edge, None), Tier 2 filtering (LOW confidence, max limit), bridge import verification, empty candidates

## Decisions Made

- `asyncio.run_in_executor(None, functools.partial(subprocess.run, ...))` used for subprocess offloading; the default ThreadPoolExecutor is sufficient for typical 1-5 concurrent invocations
- Price sanitization uses a sliding 100-char window: any decimal number (2+ decimal places) near "price", "prices", "trading", "trades", "traded", "currently", or "market" is replaced with `[REDACTED]`
- Tier 2 receives identical prompt structure to Tier 1 — only the template file differs (more emphasis on thoroughness and multi-scenario analysis); no Sonnet output is passed through
- `avg_probability` uses integer division `//` to stay consistent with the `int` type expected by `RulesEngine.evaluate(ai_probability: int)`
- `final_confidence` picks the higher confidence tier (rank: HIGH=2, MEDIUM=1, LOW=0) rather than always taking Tier 2, because Tier 2 may occasionally be less certain on edge cases

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None — all tests passed on first run; lint clean on first check.

## User Setup Required

None - no external service configuration required. Claude CLI invocation is done by the pipeline at runtime; no additional setup needed here.

## Next Phase Readiness

- `ClaudeRunner`, `ClaudeAnalysis`, `JSON_SCHEMA` ready for import by any module needing Claude analysis
- `AnalysisPipeline` and `run_analysis()` ready for Phase 4 scheduler to call on a daily cron
- `prompts/tier1_scan.md` and `prompts/tier2_deep.md` can be iterated without code changes
- No blockers; all 135 Phase 2 tests pass, lint clean

---
*Phase: 02-analysis-pipeline*
*Completed: 2026-03-28*

## Self-Check: PASSED

- FOUND: scout/analysis/claude_runner.py
- FOUND: scout/analysis/pipeline.py
- FOUND: prompts/tier1_scan.md
- FOUND: prompts/tier2_deep.md
- FOUND: tests/test_claude_runner.py
- FOUND: tests/test_pipeline.py
- FOUND: .planning/phases/02-analysis-pipeline/02-03-SUMMARY.md
- FOUND commit: 6bed063 (feat(02-03): Claude runner and price-blind prompt templates)
- FOUND commit: 6af03e4 (feat(02-03): Analysis pipeline orchestrator with two-tier Claude analysis)
