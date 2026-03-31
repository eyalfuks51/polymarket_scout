---
phase: 20-paper-trading-logger
plan: "02"
subsystem: database
tags: [sqlite, sqlalchemy, paper-trading, async, gamma-api, cli, rich]

# Dependency graph
requires:
  - phase: 20-paper-trading-logger
    plan: "01"
    provides: PaperTradeLogRow, get_pending_trades, log_buy_signal, paper_trade_logs table
  - phase: 14-market-data
    provides: GammaClient.fetch_market_by_condition for resolution check

provides:
  - resolve_trades(session) async function — queries Gamma API, updates outcome + P&L for resolved trades
  - scout paper-resolve CLI command — one-command resolution loop
  - Closed paper trading loop: log BUY signal -> check resolution -> compute P&L

affects:
  - v2.0 evaluation loop
  - future calibration data (resolved paper trades feed Brier score pipeline)

# Tech tracking
tech-stack:
  added: []
  patterns:
    - GammaClient created with try/finally close pattern (same as pipeline.py scan_markets)
    - Inner import of GammaClient inside resolve_trades to avoid circular imports
    - Per-trade exception handling: each market check independent, failures continue loop
    - Patch at scout.clients.gamma.GammaClient in tests (function-level import requires source module patch)

key-files:
  created: []
  modified:
    - scout/paper_trader.py
    - scout/cli/bridge.py
    - tests/test_paper_trader.py

key-decisions:
  - "Patch target is scout.clients.gamma.GammaClient (not scout.paper_trader.GammaClient) because GammaClient is imported inside the function body at call time"
  - "resolve_trades commits after each successful resolution (not batch) — individual failures don't roll back others"
  - "winning_outcome normalized via .upper() — 'Yes'/'No' from Gamma API -> 'YES'/'NO' for side comparison"
  - "paper-resolve uses asyncio.run(_resolve_trades_async) helper, same pattern as other async CLI commands"

patterns-established:
  - "Function-level import + module-level patch: when importing inside function, patch the source module not the importing module"

requirements-completed: [TRADE-04]

# Metrics
duration: 8min
completed: 2026-03-31
---

# Phase 20 Plan 02: Paper Trading Resolution Summary

**Automatic paper trade resolution via Gamma API: resolve_trades async function with per-trade P&L computation and paper-resolve CLI command closes the paper trading loop**

## Performance

- **Duration:** 8 min
- **Started:** 2026-03-31T23:38:11Z
- **Completed:** 2026-03-31T23:46:00Z
- **Tasks:** 1 (TDD: RED + GREEN)
- **Files modified:** 3

## Accomplishments
- resolve_trades async function: queries Gamma API for each pending trade, updates actual_outcome + pnl for resolved markets, skips active/missing markets gracefully
- P&L formula implemented: win = stake * (1/entry_price - 1), loss = -stake
- paper-resolve CLI command: runs resolution, reports count, directs to paper-results
- All 17 paper_trader tests pass (11 from Plan 01 + 6 new resolve_trades tests)

## Task Commits

Each task was committed atomically:

1. **Task 1 (RED): add failing tests for resolve_trades** - `b4e56ef` (test)
2. **Task 1 (GREEN): implement resolve_trades and paper-resolve CLI** - `eb61e57` (feat)

**Plan metadata:** (docs commit pending)

_Note: TDD task — separate RED/GREEN commits_

## Files Created/Modified
- `scout/paper_trader.py` - Added resolve_trades async function with Gamma API integration and P&L computation
- `scout/cli/bridge.py` - Added paper-resolve command and _resolve_trades_async helper
- `tests/test_paper_trader.py` - Added 6 tests covering all resolve_trades behaviors (win, loss, active skip, not-found skip, count, P&L formula)

## Decisions Made
- Patch target for tests is `scout.clients.gamma.GammaClient` — because GammaClient is imported inside the function body, `unittest.mock.patch` must target where the class is defined, not where it's used
- Per-trade exception handling with try/except: each market check is independent, one failure continues the loop
- winning_outcome normalization via `.upper()` — Gamma API returns "Yes"/"No", internal storage uses "YES"/"NO"
- asyncio.run pattern for CLI command, consistent with all other async CLI commands in bridge.py

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Market model requires question field**
- **Found during:** Task 1 GREEN (test execution)
- **Issue:** Plan's interface summary showed Market(condition_id, winning_outcome, active) but pydantic model requires question field
- **Fix:** Added question="Will X happen?" to all test Market constructions
- **Files modified:** tests/test_paper_trader.py
- **Verification:** All 6 resolve_trades tests pass
- **Committed in:** eb61e57

**2. [Rule 1 - Bug] Mock patch path corrected**
- **Found during:** Task 1 GREEN (test execution)
- **Issue:** `patch("scout.paper_trader.GammaClient")` fails because GammaClient is imported inside the function — attribute doesn't exist on the module
- **Fix:** Changed patch target to `scout.clients.gamma.GammaClient` (source module patch)
- **Files modified:** tests/test_paper_trader.py
- **Verification:** All 6 resolve_trades tests pass
- **Committed in:** eb61e57

---

**Total deviations:** 2 auto-fixed (both Rule 1 - bug fixes in test setup)
**Impact on plan:** Both fixes required for test correctness. No scope creep. Implementation code unchanged.

## Issues Encountered

Pre-existing: `tests/test_db.py::test_all_eight_tables_created` fails because it expects 8 tables but the DB now has 10 (paper_trade_logs from Plan 01, position_reevals). Confirmed pre-existing before my changes — not introduced by Plan 02.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- Paper trading loop is now complete: BUY signals auto-logged, resolutions auto-fetched, P&L computed
- v2.0 milestone (phases 14-20) fully shipped
- To use: run `scout paper-resolve` periodically to check for resolved markets
- Resolved trades feed into `scout paper-results` P&L table

---
*Phase: 20-paper-trading-logger*
*Completed: 2026-03-31*

## Self-Check: PASSED

All files verified:
- scout/paper_trader.py: FOUND
- scout/cli/bridge.py: FOUND
- tests/test_paper_trader.py: FOUND
- .planning/phases/20-paper-trading-logger/20-02-SUMMARY.md: FOUND

All commits verified:
- b4e56ef (test RED): FOUND
- eb61e57 (feat GREEN): FOUND
