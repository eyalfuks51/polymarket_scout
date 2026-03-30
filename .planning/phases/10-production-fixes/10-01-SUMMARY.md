---
phase: 10-production-fixes
plan: 01
subsystem: trading
tags: [executor, guard-clauses, prompt-engineering, tdd, paper-trading]

# Dependency graph
requires:
  - phase: 09-paper-trading
    provides: PaperTradeExecutor and PositionRow models this plan hardens
provides:
  - Duplicate position guard in PaperTradeExecutor.execute_trade()
  - Zero/below-minimum trade size guard in PaperTradeExecutor.execute_trade()
  - De-anchored tier1_scan.md prompt with explicit price-referencing prohibitions
affects: [phase-11-parallel-analysis, phase-12-whale-tracker]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Guard-clause pattern: early-return None before balance check for skip conditions"
    - "TDD RED-GREEN workflow for executor guard additions"
    - "Prompt constraints section placed before INSTRUCTIONS to front-load prohibitions"

key-files:
  created: []
  modified:
    - scout/trading/executor.py
    - tests/test_executor.py
    - prompts/tier1_scan.md

key-decisions:
  - "execute_trade return type widened to TradeRow | None — callers must handle None"
  - "Min trade size hardcoded at $5 in executor guard (mirrors RulesConfig.min_trade_size default)"
  - "CONSTRAINTS section placed before INSTRUCTIONS in prompt so LLM reads prohibitions first"

patterns-established:
  - "Guard-clause early-return: duplicate position check before balance check"
  - "execute_trades: check 'if trade is not None' before appending to results list"

requirements-completed: [PERF-02, PERF-03, QUAL-01]

# Metrics
duration: 18min
completed: 2026-03-30
---

# Phase 10 Plan 01: Production Fixes — Guard Clauses and Prompt De-anchoring Summary

**Duplicate position guard and zero-size trade guard added to PaperTradeExecutor, plus explicit price-referencing prohibitions in tier1_scan.md prompt**

## Performance

- **Duration:** 18 min
- **Started:** 2026-03-30T10:35:00Z
- **Completed:** 2026-03-30T10:53:00Z
- **Tasks:** 2
- **Files modified:** 3

## Accomplishments

- Added Step 0a to execute_trade: queries PositionRow for any open position on condition_id before proceeding, returns None and logs skip message if found
- Added Step 0b to execute_trade: returns None and logs skip message if position_size_usd <= 0 or below $5 minimum threshold
- Updated execute_trades to handle None returns (if trade is not None before append)
- Added 4 new guard-clause tests via TDD RED-GREEN cycle (all 20 executor tests pass)
- De-anchored tier1_scan.md with CONSTRAINTS section prohibiting use of betting odds, sportsbook lines, and prediction market prices from any platform

## Task Commits

Each task was committed atomically:

1. **RED: Guard clause tests** - `f5770fc` (test)
2. **GREEN: Guard clause implementation + test fix** - `ec1121d` (feat)
3. **Task 2: De-anchor tier1 prompt** - `b8d5ca4` (feat)

**Plan metadata:** (pending final commit)

_Note: Task 1 used TDD — test commit (RED) followed by implementation commit (GREEN)_

## Files Created/Modified

- `scout/trading/executor.py` - Added guard clauses in execute_trade(); widened return type to TradeRow | None; updated execute_trades() to skip None returns
- `tests/test_executor.py` - Added dup_market/dup_recommendation fixtures and TestGuardClauses class with 4 tests; fixed test_sequential_trades to use distinct condition_ids
- `prompts/tier1_scan.md` - Added CONSTRAINTS section before INSTRUCTIONS; added inline reminder in step 1 to avoid market price data

## Decisions Made

- Return None (not raise) for skipped trades — consistent with InsufficientBalanceError handling pattern where execute_trades catches and logs, not propagates
- $5 min_trade_size hardcoded in executor guard (not read from config) — simplest correct fix; matches the RulesEngine default; config-driven version deferred
- CONSTRAINTS placed before INSTRUCTIONS so LLM reads prohibitions before being told to search the web

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed test_sequential_trades_accumulate_balance_decrement**
- **Found during:** Task 1 GREEN phase
- **Issue:** Existing test used same condition_id ("0xtest_market") for both trades. After adding duplicate position guard, second trade was skipped, causing balance assertion to fail (180.0 vs expected 160.0).
- **Fix:** Updated test to use two distinct markets ("0xtest_market" and "dup-market") by adding dup_market/dup_recommendation fixtures as parameters.
- **Files modified:** tests/test_executor.py
- **Verification:** All 20 executor tests pass
- **Committed in:** ec1121d (Task 1 feat commit)

---

**Total deviations:** 1 auto-fixed (Rule 1 - existing test broken by new guard)
**Impact on plan:** Necessary correction — the old test was testing an implicit assumption (same market, two trades) that the new guard correctly prevents in production. Fix is correct and minimal.

## Issues Encountered

- Pre-existing failure in `tests/test_rules.py::TestEdgeRule::test_edge_below_min_fails` — confirmed present before our changes via git stash. Out of scope for this plan. Logged to deferred-items.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Executor hardened against duplicate positions and ghost trades — Phase 11 parallel analysis can safely call execute_trades() concurrently per market
- De-anchored prompt reduces probability anchoring bias in AI estimates
- Pre-existing `test_rules.py::TestEdgeRule::test_edge_below_min_fails` failure should be investigated in a future plan (rules.py edge validation logic)

---
*Phase: 10-production-fixes*
*Completed: 2026-03-30*
