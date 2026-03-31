---
phase: 18-adversarial-debate
plan: 02
subsystem: api
tags: [anthropic, claude-opus, debate, calibrator, prediction-markets, asyncio, rich]

# Dependency graph
requires:
  - phase: 18-adversarial-debate-01
    provides: BearCase, BullCase, AgentUsage, _run_bear, _run_bull, BEAR_SYSTEM_PROMPT, BULL_SYSTEM_PROMPT
  - phase: 17-context-aggregation
    provides: generate_context_report, ContextReport
  - phase: 16-fair-value-engine
    provides: compute_fair_value, FairValueResult
provides:
  - DebateResult dataclass with per-agent usage (bear_usage, bull_usage, calibrator_usage, total_cost_usd)
  - CALIBRATOR_SYSTEM_PROMPT (neutral synthesizer, JSON output, no web search)
  - _parse_calibrator_response (JSON extraction, clamping to [-0.10, +0.10])
  - _run_calibrator (async Opus agent, pure synthesis)
  - compute_confidence (disagreement score -> HIGH/MEDIUM/LOW)
  - compute_recommendation (deterministic Python, confidence-tiered sizing)
  - run_debate orchestrator (full pipeline: context -> fair_value -> bear+bull parallel -> calibrator)
  - CLI: py -m scout.debate <condition_id> with Rich cost breakdown
affects: [19-pipeline-integration, telegram-alerts, sizing-engine]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - Deterministic recommendation in Python (not LLM) with confidence-tiered sizing
    - Graceful degradation pattern with forced LOW confidence + zero AgentUsage on failure
    - Calibrator bounded adjustment: calibrated_prob = clamp(fair_value + calibrator_adj, 0.05, 0.95)
    - Per-agent cost tracking assembled into DebateResult for full cost transparency
    - Single retry with 2s backoff on APIError for Bear/Bull agents

key-files:
  created: []
  modified:
    - scout/debate.py
    - tests/test_debate.py

key-decisions:
  - "Recommendation computed deterministically in Python — NOT by LLM — for auditability and determinism"
  - "Calibrator bounded to ±10pp from fair_value; extraordinary_flag surfaced but never auto-overrides clamp"
  - "Graceful degradation: single agent failure forces LOW confidence and uses zero-cost AgentUsage"
  - "Per-agent AgentUsage in DebateResult provides full cost transparency (bear + bull + calibrator + total)"

patterns-established:
  - "compute_recommendation: LOW->SKIP, MEDIUM+5pp->half, HIGH+3pp->normal (deterministic, all 6 branches tested)"
  - "compute_confidence: <15pp->HIGH, 15-30pp->MEDIUM, >30pp->LOW from disagreement_score"
  - "Calibrator no web search: pure synthesis from bear+bull+context+fair_value"

requirements-completed: [DBT-03, DBT-04]

# Metrics
duration: 5min
completed: 2026-03-31
---

# Phase 18 Plan 02: Adversarial Debate Calibrator and Orchestrator Summary

**Calibrator agent + deterministic recommendation engine completing the 3-agent adversarial debate pipeline with per-agent cost tracking and graceful degradation**

## Performance

- **Duration:** 5 min
- **Started:** 2026-03-31T16:45:27Z
- **Completed:** 2026-03-31T16:51:02Z
- **Tasks:** 2
- **Files modified:** 2

## Accomplishments

- Calibrator agent synthesizes bear+bull cases into a bounded adjustment (±10pp from fair_value), with extraordinary evidence flagging that never auto-overrides the clamp
- compute_recommendation is pure deterministic Python (not LLM): LOW->SKIP, MEDIUM+5pp->BUY/SKIP(half), HIGH+3pp->BUY/SKIP(normal)
- run_debate orchestrates the full pipeline: context -> fair_value -> parallel bear+bull -> calibrator -> DebateResult with per-agent AgentUsage and total_cost_usd
- CLI (py -m scout.debate) displays Rich panel with market info, bear/bull cases, calibrated output, and cost breakdown per agent

## Task Commits

Each task was committed atomically (TDD: test then feat):

1. **Test RED: DebateResult, calibrator, compute_recommendation, compute_confidence** - `487dcec` (test)
2. **Task 1: DebateResult, calibrator, compute_recommendation, compute_confidence** - `3e81f5a` (feat)
3. **Task 2: run_debate orchestrator and CLI entry point** - `676b18e` (feat)

## Files Created/Modified

- `scout/debate.py` - Added DebateResult, compute_confidence, compute_recommendation, CALIBRATOR_SYSTEM_PROMPT, _parse_calibrator_response, _run_calibrator, retry helpers, run_debate, CLI
- `tests/test_debate.py` - Added TestComputeRecommendation (10 tests), TestComputeConfidence (7 tests), TestParseCalibratorResponse (6 tests), TestDebateResultStructure (8 tests) — 71 total

## Decisions Made

- Recommendation deterministically computed in Python (not LLM) for auditability — matches CONTEXT.md locked decision
- Extraordinary flag surfaced to user in DebateResult but never auto-overrides ±10pp clamp — transparency without automation risk
- Graceful degradation: agent failure -> degraded case (empty factors, 0.5 prob) + forced LOW confidence + zero-cost AgentUsage
- Per-agent AgentUsage in DebateResult provides full cost transparency for all three debate agents

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Phase 18 complete: full adversarial debate pipeline (bear + bull + calibrator + recommendation) is ready for Phase 19 integration
- run_debate(market, context=None, fv_result=None) is the clean public API for Phase 19 pipeline
- DebateResult.recommendation and DebateResult.sizing_tier drive trade execution logic in Phase 19
- Cost breakdown fields (bear_usage, bull_usage, calibrator_usage, total_cost_usd) ready for Telegram alert inclusion

---
*Phase: 18-adversarial-debate*
*Completed: 2026-03-31*
