---
phase: 29-v2-0-portfolio-management
plan: "01"
subsystem: database
tags: [sqlite, sqlalchemy, clob, paper-trading, mtm, portfolio, migration]

# Dependency graph
requires:
  - phase: 28-paper-trade-dashboard
    provides: PaperTradeLogRow model, PortfolioSnapshotRow model, resolve_trades(), paper-resolve CLI
provides:
  - current_price + unrealized_pnl columns on paper_trade_logs table with additive migration
  - run_mtm() coroutine: fetch CLOB midpoints, update open trades, settle resolved, record snapshot
  - scout paper-mtm CLI command for full MTM lifecycle
affects:
  - dashboard (PaperTradesPanel will show current_price/unrealized_pnl from updated rows)
  - portfolio_snapshots table (new rows written after each MTM run)

# Tech tracking
tech-stack:
  added: []
  patterns:
    - Additive SQLite migration using sa_inspect + ALTER TABLE ADD COLUMN (reuse of Phase 28 pattern)
    - Async dual-client pattern: GammaClient for market metadata, ClobClient for live midpoint
    - MTM run_mtm() coroutine uses try/finally to close both clients regardless of errors
    - Per-trade error handling: skip individual failures rather than aborting entire MTM run

key-files:
  created: []
  modified:
    - scout/db/models.py
    - scout/db/engine.py
    - scout/paper_trader.py
    - scout/cli/bridge.py

key-decisions:
  - "MTM unrealized P&L formula: shares = stake/entry_price; unrealized = (midpoint - entry) * shares for YES, negated for NO"
  - "run_mtm() handles zero-open-trades case by recording snapshot with zeroed unrealized P&L (no-op price loop)"
  - "Per-trade try/except skips individual Gamma/CLOB failures to maximize update coverage per run"

patterns-established:
  - "Multi-client async pattern: create both GammaClient + ClobClient at run_mtm start, close in finally block"
  - "_migrate_paper_trade_logs_mtm follows same sa_inspect check-then-ALTER pattern as existing migration"

requirements-completed: [PORT-01, PORT-02, PORT-03, PORT-04]

# Metrics
duration: 3min
completed: 2026-04-07
---

# Phase 29 Plan 01: MTM Infrastructure Summary

**Live CLOB mark-to-market engine with unrealized P&L tracking, automated settlement, and portfolio snapshot recording via scout paper-mtm CLI**

## Performance

- **Duration:** ~3 min
- **Started:** 2026-04-07T22:06:27Z
- **Completed:** 2026-04-07T22:08:54Z
- **Tasks:** 2
- **Files modified:** 4

## Accomplishments
- Added `current_price` and `unrealized_pnl` columns to `paper_trade_logs` with additive SQLite migration (no data loss for existing rows)
- Implemented `run_mtm()` async coroutine: fetches YES-side CLOB midpoints for all open trades, computes unrealized P&L (quarter-Kelly shares model), runs settlement, records `PortfolioSnapshotRow`
- Registered `scout paper-mtm` CLI command that prints a formatted MTM summary (prices updated, settled count, balance, unrealized P&L, win rate)

## Task Commits

Each task was committed atomically:

1. **Task 1: Add current_price + unrealized_pnl columns with additive migration** - `510865f` (feat)
2. **Task 2: Implement run_mtm() coroutine and scout paper-mtm CLI command** - `0c43101` (feat)

**Plan metadata:** (docs commit below)

## Files Created/Modified
- `scout/db/models.py` - Added `current_price` and `unrealized_pnl` as nullable Float columns to `PaperTradeLogRow`
- `scout/db/engine.py` - Added `_migrate_paper_trade_logs_mtm()` migration; registered in `_run_migrations()`
- `scout/paper_trader.py` - Added `run_mtm()` coroutine + imported `PortfolioSnapshotRow`
- `scout/cli/bridge.py` - Added `paper-mtm` Click command and `_run_mtm_async()` helper

## Decisions Made
- MTM unrealized P&L formula: `shares = stake / entry_price; unrealized = (midpoint - entry) * shares` for YES; negated for NO side — consistent with quarter-Kelly share model
- `run_mtm()` handles zero-open-trades gracefully: skips price fetch loop, still records a snapshot with zeroed unrealized P&L
- Per-trade `try/except` around Gamma + CLOB calls so one bad market doesn't abort the entire MTM run

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
- Pre-existing pytest/Python 3.14 compatibility issue prevents running `py -m pytest` (captured in STATE.md, not caused by this plan). All verification was done via direct Python imports and Click test runner.

## User Setup Required

None - no external service configuration required. `scout paper-mtm` uses existing CLOB/Gamma credentials already configured.

## Next Phase Readiness
- MTM infrastructure complete; `scout paper-mtm` can be run via cron/scheduler to keep portfolio self-updating
- Dashboard (Phase 28) will display live `current_price` and `unrealized_pnl` from updated rows automatically
- `portfolio_snapshots` table now accumulates time-series data after each MTM run

---
*Phase: 29-v2-0-portfolio-management*
*Completed: 2026-04-07*
