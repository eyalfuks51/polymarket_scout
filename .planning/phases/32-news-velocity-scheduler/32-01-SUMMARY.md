---
phase: 32-news-velocity-scheduler
plan: "01"
subsystem: automation
tags: [apscheduler, daemon, scheduler, news, cli, trading-hours]

# Dependency graph
requires:
  - phase: 31-news-action-engine
    provides: reeval_on_news, execute_reeval_action, send_news_action_alert
  - phase: 30-news-check-engine
    provides: check_all_open_trades, NewsCheckResult
provides:
  - APScheduler BlockingScheduler daemon (scout/news_daemon.py) with 15-min interval job and trading-hours guard
  - news-daemon CLI command registered on cli (scout/cli/bridge.py)
affects: [future scheduler phases, CI/CD automation, production deployment]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Lazy imports inside async body to avoid circular imports (same pattern as bridge.py)"
    - "BlockingScheduler with immediate first-run before scheduler.start()"
    - "Trading-hours guard using datetime.now().hour (local time)"

key-files:
  created:
    - scout/news_daemon.py
  modified:
    - scout/cli/bridge.py

key-decisions:
  - "run_daemon fires _run_news_cycle immediately on startup before APScheduler takes over the 15-min interval — ensures no 15-min cold start delay"
  - "scheduler.shutdown(wait=False) in finally block prevents hanging threads on Ctrl-C or SIGTERM"
  - "Trading-hours guard is 08:00 inclusive, 22:00 exclusive — daemon stays alive but skips job body outside window"

patterns-established:
  - "Daemon pattern: immediate first-run + BlockingScheduler interval loop + KeyboardInterrupt/SystemExit catch"
  - "All news-related imports are lazy (inside function body) to prevent circular import chains"

requirements-completed: [NEWS-04, NEWS-06]

# Metrics
duration: 12min
completed: 2026-04-08
---

# Phase 32 Plan 01: News Velocity Scheduler Summary

**APScheduler BlockingScheduler daemon (`scout news-daemon`) that auto-fires the news-check + reeval pipeline every 15 minutes during 08:00-22:00 local trading hours**

## Performance

- **Duration:** 12 min
- **Started:** 2026-04-08T16:13:11Z
- **Completed:** 2026-04-08T16:25:00Z
- **Tasks:** 2
- **Files modified:** 2

## Accomplishments

- Created `scout/news_daemon.py` with `run_daemon()` entry point — APScheduler BlockingScheduler with 15-min interval job
- Trading-hours guard (`_is_trading_hours()`) ensures API calls only fire 08:00-22:00 local time; daemon stays alive but skips job body outside window
- Immediate first-run on startup before scheduler loop starts (eliminates 15-min cold start delay)
- Per-material-result pipeline: `reeval_on_news` + `execute_reeval_action` + Telegram alert, with per-trade exception isolation
- `news-daemon` CLI command registered in `bridge.py` — `scout news-daemon --help` prints docstring cleanly

## Task Commits

Each task was committed atomically:

1. **Task 1: Build scout/news_daemon.py with APScheduler and trading-hours guard** - `f88f8ec` (feat)
2. **Task 2: Wire `scout news-daemon` CLI command in bridge.py** - `98c5d3b` (feat)

**Plan metadata:** (docs commit pending)

## Files Created/Modified

- `scout/news_daemon.py` — Daemon module with `run_daemon()` entry point, `_is_trading_hours()` guard, `_run_news_cycle()` and `_run_news_cycle_async()` pipeline runner
- `scout/cli/bridge.py` — Added `@cli.command("news-daemon")` wired to `run_daemon()`

## Decisions Made

- `run_daemon()` fires `_run_news_cycle()` immediately before `scheduler.start()` so there's no 15-min wait on first launch
- `scheduler.shutdown(wait=False)` in the `finally` block prevents threads from hanging on exit
- All imports inside `_run_news_cycle_async()` are lazy (PLC0415-suppressed) to match existing bridge.py pattern and avoid circular imports

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

- `python` command not available in shell (Windows alias issue); used `uv run python` as established pattern throughout project — no code changes needed.
- Pre-existing pytest infrastructure failures (I/O operation on closed file) — not related to this plan's changes; noted in STATE.md as pre-existing.

## User Setup Required

None - no external service configuration required. The daemon reuses existing `TELEGRAM_BOT_TOKEN`/`TELEGRAM_CHAT_ID` env vars set up in prior phases.

## Next Phase Readiness

- `scout news-daemon` is runnable — closes the automation gap where news-checking required manual per-market CLI invocations
- Ready for any remaining Phase 32 plans (scheduling configuration, systemd/Windows service integration if planned)
- Pre-existing test failures (test_rules.py, test_pipeline.py, test_bridge.py, test_context_engine.py) remain out of scope

## Self-Check: PASSED

- scout/news_daemon.py — FOUND
- .planning/phases/32-news-velocity-scheduler/32-01-SUMMARY.md — FOUND
- Commit f88f8ec — FOUND
- Commit 98c5d3b — FOUND

---
*Phase: 32-news-velocity-scheduler*
*Completed: 2026-04-08*
