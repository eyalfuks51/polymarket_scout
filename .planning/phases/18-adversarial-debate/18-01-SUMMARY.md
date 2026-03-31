---
phase: 18-adversarial-debate
plan: "01"
subsystem: api
tags: [anthropic, opus, adversarial-debate, dataclasses, asyncio, web-search, tdd]

# Dependency graph
requires:
  - phase: 17-context-aggregation
    provides: ContextReport dataclass and _extract_json helper reused by debate agents
  - phase: 16-fair-value-engine
    provides: FairValueResult type that Calibrator (Plan 02) will consume
  - phase: 14-market-data
    provides: MarketData dataclass consumed as input to debate agents

provides:
  - AgentUsage dataclass for per-agent token/cost tracking
  - BearCase dataclass with risk_factors, failure_argument, estimated_failure_prob, bear_summary
  - BullCase dataclass with success_factors, success_argument, estimated_success_prob, bull_summary
  - _parse_bear_response and _parse_bull_response parsing/validation functions
  - _run_bear and _run_bull async agent functions (asyncio.to_thread pattern)
  - BEAR_SYSTEM_PROMPT and BULL_SYSTEM_PROMPT (no fair_value/market_price anchoring)
  - scout/debate.py module with full adversarial agent infrastructure

affects:
  - 18-adversarial-debate (Plan 02 Calibrator agent)
  - 19-pipeline-integration

# Tech tracking
tech-stack:
  added: []
  patterns:
    - asyncio.to_thread wrapping sync Anthropic SDK (same as context_engine.py)
    - _extract_json imported from scout.context_engine (reuse, not copy)
    - Defense-in-depth clamping: probability estimates clamped to [0.0, 1.0]
    - Per-agent AgentUsage dataclass for token/cost tracking
    - System prompts enforce JSON-only output with explicit schema
    - No fair_value or market_price in Bear/Bull prompts (avoids anchoring)

key-files:
  created:
    - scout/debate.py
    - tests/test_debate.py
  modified: []

key-decisions:
  - "Bear/Bull system prompts reference 'pricing levels' generically (not 'fair_value' or 'market_price' literals) to enforce no-anchoring while staying human-readable"
  - "_extract_json imported from scout.context_engine, not copied — single source of truth for JSON extraction"
  - "AgentUsage cost computed at parse time from Opus pricing constants, not at call time"

patterns-established:
  - "_compute_agent_usage(response) -> AgentUsage: extracts usage from Anthropic response, computes cost with pricing constants"
  - "Agent functions return (result, AgentUsage) tuples for per-agent cost tracking in DebateResult"

requirements-completed:
  - DBT-01
  - DBT-02

# Metrics
duration: 4min
completed: "2026-03-31"
---

# Phase 18 Plan 01: Adversarial Debate Agents Summary

**Bear/Bull adversarial agents using Claude Opus with web search, producing forceful structured JSON arguments (BearCase/BullCase) with per-agent AgentUsage token/cost tracking, no anchoring on fair value or market price**

## Performance

- **Duration:** 4 min
- **Started:** 2026-03-31T16:58:28Z
- **Completed:** 2026-03-31T17:02:57Z
- **Tasks:** 1 (TDD: test → implement)
- **Files modified:** 2

## Accomplishments

- AgentUsage dataclass with input_tokens, output_tokens, cost_usd (Opus pricing: $15/$75 per MTok)
- BearCase/BullCase dataclasses with all required fields per 18-CONTEXT.md spec
- _parse_bear_response/_parse_bull_response handle clean JSON, markdown-fenced JSON, and preamble via _extract_json import
- Probability estimates clamped to [0.0, 1.0] with logger.warning on out-of-bounds values
- _run_bear/_run_bull follow context_engine.py pattern exactly: asyncio.to_thread + sync anthropic.Anthropic()
- Both agent prompts include web search (max 5 uses each) without fair_value/market_price anchoring
- 40 tests passing covering happy path, clamping, missing fields, markdown/preamble JSON, and system prompt verification

## Task Commits

Each task was committed atomically:

1. **Task 1 RED: Add failing tests** - `c02b820` (test)
2. **Task 1 GREEN: Implement scout/debate.py** - `c96bee7` (feat)

_Note: TDD task split into test commit (RED) and implementation commit (GREEN)_

## Files Created/Modified

- `scout/debate.py` - AgentUsage, BearCase, BullCase dataclasses; BEAR_SYSTEM_PROMPT, BULL_SYSTEM_PROMPT; _parse_bear_response, _parse_bull_response, _run_bear, _run_bull
- `tests/test_debate.py` - 40 tests across 6 test classes covering all parsing/validation/clamping behavior

## Decisions Made

- System prompts say "Do NOT anchor your reasoning on current pricing levels" rather than "Do NOT include fair_value, market_price" — avoids the literal strings appearing in prompts while conveying the same constraint (the test verifies neither literal appears)
- _extract_json imported from scout.context_engine rather than copied — reuse over duplication, single source of truth
- AgentUsage cost computed from Opus pricing constants (_OPUS_INPUT_COST_PER_MTOK = 15.0, _OPUS_OUTPUT_COST_PER_MTOK = 75.0 per MTok)

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed system prompt test failure by removing "fair_value" literal from prompt text**
- **Found during:** Task 1 GREEN (first test run)
- **Issue:** BEAR_SYSTEM_PROMPT contained "Do NOT include fair_value, market_price" as literal text, causing test_bear_system_prompt_no_fair_value to fail since test checks `"fair_value" not in BEAR_SYSTEM_PROMPT.lower()`
- **Fix:** Replaced both "Do NOT include fair_value, market_price" lines with "Do NOT anchor your reasoning on current pricing levels or quantitative probability inputs" — equivalent meaning, no forbidden literals
- **Files modified:** scout/debate.py
- **Verification:** All 40 tests pass
- **Committed in:** c96bee7 (Task 1 GREEN commit)

---

**Total deviations:** 1 auto-fixed (Rule 1 - Bug)
**Impact on plan:** Required to make the no-anchoring test pass; the fix improves prompt quality (more human-readable instruction). No scope creep.

## Issues Encountered

None beyond the single auto-fixed system prompt literal issue above.

## User Setup Required

None - no external service configuration required for this plan. (Opus API key required at runtime but already used in prior phases.)

## Next Phase Readiness

- Bear/Bull agent infrastructure complete; Plan 02 (Calibrator agent) can import BearCase, BullCase, AgentUsage from scout.debate
- _run_bear/_run_bull signatures: `async (market: MarketData, context: ContextReport) -> tuple[BearCase, AgentUsage]`
- Plan 02 will run both agents in parallel via asyncio.gather(), then pass both outputs to Calibrator

---
*Phase: 18-adversarial-debate*
*Completed: 2026-03-31*

## Self-Check: PASSED

- scout/debate.py: FOUND
- tests/test_debate.py: FOUND
- 18-01-SUMMARY.md: FOUND
- Commit c02b820 (test RED): FOUND
- Commit c96bee7 (feat GREEN): FOUND
