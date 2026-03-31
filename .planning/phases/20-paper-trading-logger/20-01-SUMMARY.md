---
phase: 20-paper-trading-logger
plan: "01"
subsystem: database
tags: [sqlite, sqlalchemy, paper-trading, kelly-criterion, cli, rich]

# Dependency graph
requires:
  - phase: 19-pipeline-integration
    provides: AnalysisReport, scan_markets with BUY signal flow, DebateResult
  - phase: 16-fair-value-engine
    provides: FairValueResult with edge field
  - phase: 14-market-data
    provides: MarketData dataclass
provides:
  - PaperTradeLogRow ORM model (paper_trade_logs SQLite table)
  - log_buy_signal(session, report) -> PaperTradeLogRow
  - get_pending_trades(session) -> list[PaperTradeLogRow]
  - get_results_summary(session) -> dict with P&L totals
  - scout paper-results CLI command (resolved trade table with P&L)
  - scout paper-pending CLI command (open trade table)
  - Auto-logging from scan_markets pipeline (non-fatal)
affects:
  - v2.0 evaluation loop
  - future real-money trade sizing decisions

# Tech tracking
tech-stack:
  added: []
  patterns:
    - Quarter-Kelly sizing: bankroll * 0.25 * abs(edge), capped at 5% bankroll
    - Binary market P&L: win = stake * (1/entry - 1), loss = -stake
    - Non-fatal paper trade logging (same try/except pattern as Telegram alerts)
    - No FK constraint on paper_trade_logs.condition_id (paper trades may reference non-local markets)

key-files:
  created:
    - scout/paper_trader.py
    - tests/test_paper_trader.py
  modified:
    - scout/db/models.py
    - scout/pipeline.py
    - scout/cli/bridge.py

key-decisions:
  - "PaperTradeLogRow.condition_id has no FK to markets table — paper trades may reference markets not in local DB"
  - "Paper trade logging in scan_markets is non-fatal (try/except, log warning) — same pattern as Telegram alerts"
  - "Edge source for stake sizing is fv_result.edge (Phase 1 edge) per existing send_v2_signal convention"
  - "BANKROLL=1000.0, MAX_POSITION_PCT=0.05 as module-level constants (easy to adjust)"
  - "quarter_kelly_stake capped at 5% bankroll to prevent over-sizing on large edges"

patterns-established:
  - "Paper trade auto-logging: import inside try block to avoid startup failures"
  - "CLI paper commands use get_session() directly (no async needed — SQLite reads)"

requirements-completed: [TRADE-01, TRADE-02, TRADE-03]

# Metrics
duration: 5min
completed: 2026-03-31
---

# Phase 20 Plan 01: Paper Trading Logger Summary

**SQLite paper trade logger with quarter-Kelly sizing, auto-logging from scan_markets, and Rich CLI commands for P&L tracking**

## Performance

- **Duration:** 5 min
- **Started:** 2026-03-31T23:30:54Z
- **Completed:** 2026-03-31T23:35:06Z
- **Tasks:** 2
- **Files modified:** 5

## Accomplishments
- PaperTradeLogRow ORM model with 16 fields in paper_trade_logs table (no FK on condition_id for portability)
- scout/paper_trader.py with log_buy_signal, get_pending_trades, get_results_summary — fully tested (11 tests)
- Auto-logging wired into scan_markets after Telegram alert block, non-fatal (same try/except pattern)
- scout paper-results: Rich table of resolved trades with P&L, total P&L, win rate, wins/losses count
- scout paper-pending: Rich table of open trades with entry price, fair value, edge, confidence, resolution date

## Task Commits

Each task was committed atomically:

1. **Task 1 (RED): PaperTradeLogRow model + paper_trader tests** - `22917f8` (test)
2. **Task 1 (GREEN): Implement PaperTradeLogRow + paper_trader module** - `2a2c3ed` (feat)
3. **Task 2: Wire auto-logging into pipeline + CLI commands** - `3f57cfe` (feat)

**Plan metadata:** (docs commit pending)

_Note: Task 1 used TDD — separate RED/GREEN commits_

## Files Created/Modified
- `scout/paper_trader.py` - Core module: log_buy_signal, get_pending_trades, get_results_summary + constants
- `scout/db/models.py` - Added PaperTradeLogRow class (paper_trade_logs table)
- `scout/pipeline.py` - Added non-fatal paper trade logging after Telegram alert block in scan_markets
- `scout/cli/bridge.py` - Added paper-results and paper-pending CLI commands
- `tests/test_paper_trader.py` - 11 unit tests covering all 6 specified behaviors + edge cases

## Decisions Made
- PaperTradeLogRow.condition_id has no FK constraint — paper trades reference markets not necessarily in local DB
- Edge source for sizing is fv_result.edge (Phase 1), consistent with send_v2_signal convention
- BANKROLL=1000.0 and MAX_POSITION_PCT=0.05 as module constants for easy adjustment
- Paper trade logging in pipeline is non-fatal — caught, logged at WARNING level

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

Minor: DebateResult constructor in test fixtures required more fields than plan's interface summary showed (calibrator_adjustment, disagreement_score, extraordinary_reasoning, raw_adjustment, bear_usage, bull_usage, calibrator_usage). Fixed by reading the actual dataclass definition. No code deviation — tests adjusted to match real type.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- Paper trading logger is complete — v2.0 milestone (phases 14-20) is fully shipped
- System will auto-log BUY signals from next scan_markets run
- To review performance: run `scout paper-results` and `scout paper-pending`
- Resolution tracking (setting actual_outcome + pnl on rows) is deferred for a future update phase

---
*Phase: 20-paper-trading-logger*
*Completed: 2026-03-31*
