---
phase: 32-news-velocity-scheduler
plan: "02"
subsystem: automation
tags: [apscheduler, daemon, cost-cap, budget, sonnet, news, rate-limiting]

# Dependency graph
requires:
  - phase: 32-news-velocity-scheduler/32-01
    provides: news_daemon.py with _run_news_cycle_async, run_daemon entry point
  - phase: 31-news-action-engine
    provides: reeval_on_news, execute_reeval_action, send_news_action_alert
  - phase: 30-news-check-engine
    provides: check_news_for_trade, NewsCheckResult
provides:
  - HourlyCostBudget class with BudgetExhausted exception for Sonnet API cost control
  - HOURLY_SONNET_CAP module-level constant (default 20 calls/hour)
  - _budget singleton that persists across cycles and resets on hour boundary
  - _run_news_cycle_async enforces budget: charge(1) for news check, charge(2) for Bear+Bull reeval
  - COST CAP warning log with skipped market count when cap is hit mid-cycle
affects: [future scheduler phases, production cost monitoring, CI/CD automation]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "HourlyCostBudget: clock-hour-based auto-reset (no cron needed, checks datetime.now().hour on each charge)"
    - "Exception-as-control-flow: BudgetExhausted breaks the per-trade loop cleanly without sentinel flags"
    - "Module-level singleton (_budget) persists across APScheduler 15-min firings within same process"
    - "TDD: 5 failing tests written first, then class implemented to pass"

key-files:
  created:
    - tests/test_news_daemon.py
  modified:
    - scout/news_daemon.py

key-decisions:
  - "BudgetExhausted breaks the per-trade loop (not the cycle function) — allows cycle completion log to still fire"
  - "Per-trade iteration replaces batch check_all_open_trades — enables mid-loop abort when cap is hit"
  - "charge(1) before news check + charge(2) before reeval: skipped markets never reach send_news_action_alert"
  - "_budget is module-level singleton (not per-cycle) — correctly counts across multiple 15-min intervals within the same hour"

patterns-established:
  - "Cost-cap pattern: HourlyCostBudget.charge() raises BudgetExhausted, caught by per-item try/except in pipeline loop"
  - "Auto-reset pattern: _reset_if_new_hour() checks datetime.now().hour on each charge — no scheduled reset job needed"

requirements-completed: [NEWS-05]

# Metrics
duration: 8min
completed: 2026-04-08
---

# Phase 32 Plan 02: News Velocity Scheduler — Cost Cap Summary

**Hourly Sonnet API cost cap (20 calls/hour) via HourlyCostBudget class with auto-reset and COST CAP cutoff logging when cap is hit mid-cycle**

## Performance

- **Duration:** 8 min
- **Started:** 2026-04-08T16:16:37Z
- **Completed:** 2026-04-08T16:24:00Z
- **Tasks:** 2
- **Files modified:** 2

## Accomplishments

- `HourlyCostBudget` class with `charge(n)` that raises `BudgetExhausted` when `_count > _cap`
- Auto-reset: `_reset_if_new_hour()` checks `datetime.now().hour` on each charge — no scheduled reset needed
- Module-level `_budget` singleton persists across APScheduler 15-min cycles; resets on hour boundary
- `_run_news_cycle_async` refactored from batch to per-trade iteration with `budget.charge(1)` before news check and `budget.charge(2)` before Bear+Bull reeval — skipped markets never reach `send_news_action_alert`
- 5 TDD unit tests covering: exact-cap success, over-cap failure, hour-change reset, multi-call charges, and error message content

## Task Commits

Each task was committed atomically:

1. **Task 1: HourlyCostBudget — hourly Sonnet call tracker with BudgetExhausted exception** - `40b18c6` (feat/test, TDD)
2. **Task 2: Wire budget cap into _run_news_cycle_async with cutoff logging** - `27ac3e7` (feat)

**Plan metadata:** (docs commit pending)

## Files Created/Modified

- `scout/news_daemon.py` — Added `HOURLY_SONNET_CAP`, `BudgetExhausted`, `HourlyCostBudget`, `_budget` singleton; refactored `_run_news_cycle_async` with per-trade budget enforcement
- `tests/test_news_daemon.py` — 5 TDD unit tests for HourlyCostBudget behaviors

## Decisions Made

- `BudgetExhausted` is caught at the per-trade level inside `_run_news_cycle_async`, not at the function level — allows the cycle-complete log line to still fire even after budget exhaustion
- Per-trade iteration (replacing the old batch `check_all_open_trades` call) is essential for mid-loop abort capability
- `charge(1)` fires before `check_news_for_trade` and `charge(2)` fires before `reeval_on_news` — guarantees no partial Telegram alerts for skipped markets

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

- Pre-existing full-suite pytest failure (I/O operation on closed file) — same pre-existing issue from Plan 32-01, unrelated to this plan's changes. `tests/test_news_daemon.py` passes cleanly in isolation.

## User Setup Required

None - no external service configuration required. `HOURLY_SONNET_CAP` is a module-level constant; adjust in `scout/news_daemon.py` to change the default.

## Next Phase Readiness

- Phase 32 Plans 01+02 are complete: the news daemon is fully operational with cost controls
- `scout news-daemon` runs the APScheduler daemon with 15-min news cycles, trading-hours guard, and hourly Sonnet cap
- Ready for any remaining Phase 32 plans or Phase 33+ automation work
- Pre-existing test failures (test_rules.py, test_pipeline.py, test_bridge.py, test_context_engine.py) remain out of scope

## Self-Check: PASSED

- scout/news_daemon.py — FOUND
- tests/test_news_daemon.py — FOUND
- .planning/phases/32-news-velocity-scheduler/32-02-SUMMARY.md — FOUND
- Commit 40b18c6 — FOUND
- Commit 27ac3e7 — FOUND

---
*Phase: 32-news-velocity-scheduler*
*Completed: 2026-04-08*
