---
phase: 21-bridge-wiring-fixes
plan: 01
subsystem: cli
tags: [click, paper-trading, base-rates, bridge]

# Dependency graph
requires:
  - phase: 20-paper-trading-logger
    provides: log_buy_signal function and paper_trade_logs table
  - phase: 15-historical-base-rates
    provides: base_rates_cli Click group with collect/show subcommands
provides:
  - base_rates_cli registered in unified CLI as "base-rates" subcommand
  - paper trade auto-logging in _analyze_async for BUY signals
affects: []

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Non-fatal side-effect pattern: try/except with logger.warning for paper trade logging"

key-files:
  created: []
  modified:
    - scout/cli/bridge.py
    - tests/test_bridge.py

key-decisions:
  - "Paper trade logging in _analyze_async uses same non-fatal pattern as pipeline.py scan_markets"
  - "base_rates_cli imported at module level (not function-level) since it is always needed for CLI registration"

patterns-established:
  - "CLI subgroup registration: cli.add_command(group, 'name') after cli group definition"

requirements-completed: [CAL-01, CAL-02, TRADE-01]

# Metrics
duration: 4min
completed: 2026-04-01
---

# Phase 21 Plan 01: Bridge Wiring Fixes Summary

**Wired base_rates_cli as unified CLI subgroup and added paper trade auto-logging in analyze path for BUY signals**

## Performance

- **Duration:** 4 min
- **Started:** 2026-04-01T07:38:59Z
- **Completed:** 2026-04-01T07:43:05Z
- **Tasks:** 2
- **Files modified:** 2

## Accomplishments
- `scout base-rates collect` and `scout base-rates show` now accessible from unified CLI
- `scout analyze <url>` auto-logs paper trades for BUY_YES/BUY_NO signals (non-fatal)
- 6 new integration tests covering CLI registration, invocability, and paper trade logging paths

## Task Commits

Each task was committed atomically:

1. **Task 1: Register base_rates_cli and wire paper trade logging** - `8442645` (feat)
2. **Task 2: Add integration tests for both wiring paths** - `d5acb6e` (test)

## Files Created/Modified
- `scout/cli/bridge.py` - Added base_rates_cli import + registration, paper trade logging in _analyze_async
- `tests/test_bridge.py` - 6 new tests: CLI registration, collect/show invocability, BUY logging, SKIP no-logging, failure non-fatal

## Decisions Made
- Paper trade logging in _analyze_async uses identical non-fatal pattern as pipeline.py scan_markets (try/except, log warning)
- base_rates_cli imported at module level since CLI registration happens at import time

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
None.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- Both v2.0 audit gaps (base-rates CLI wiring and analyze paper trade logging) are now closed
- All 477 non-pre-existing tests pass

---
*Phase: 21-bridge-wiring-fixes*
*Completed: 2026-04-01*
