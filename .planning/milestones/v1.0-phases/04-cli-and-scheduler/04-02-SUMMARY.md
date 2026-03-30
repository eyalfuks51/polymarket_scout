---
phase: 04-cli-and-scheduler
plan: "02"
subsystem: cli
tags: [apscheduler, scheduler, daemon, pid-file, telegram, setup-wizard, click]

dependency_graph:
  requires:
    - phase: 04-01
      provides: run_daily_async() in scout.cli.daily, cli group in scout.cli.bridge
  provides:
    - APScheduler BlockingScheduler daemon with foreground and background modes
    - PID file management with stale PID detection
    - Separate scheduler log file (logs/scheduler.log)
    - Interactive Telegram bot setup wizard with token validation and .env persistence
    - scout scheduler start/stop/status subcommands
    - scout setup-telegram command
    - scripts/setup_telegram.py thin wrapper
  affects:
    - Phase 5 (Telegram notifications — TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID now configurable)
    - Unattended runs — scheduler enables fully automated daily pipeline

tech-stack:
  added: [apscheduler>=3.10 <4.0, tzdata, tzlocal]
  patterns:
    - APScheduler BlockingScheduler with immediate first run via next_run_time=datetime.now()
    - asyncio.run() wrapping async pipeline in sync APScheduler thread pool callback
    - PID file pattern for background daemon management with stale detection via os.kill(pid, 0)
    - RotatingFileHandler on separate log file for daemon output isolation
    - python-dotenv set_key() for .env persistence in interactive wizard

key-files:
  created:
    - scout/cli/scheduler.py
    - scout/cli/telegram_setup.py
    - scripts/setup_telegram.py
  modified:
    - scout/cli/bridge.py
    - pyproject.toml
    - .env.example

key-decisions:
  - "APScheduler 3.x pinned <4.0 to avoid alpha 4.x API (confirmed via research pitfall #1)"
  - "asyncio.run() in _run_daily_sync creates fresh event loop per APScheduler thread-pool call — correct pattern for sync/async boundary"
  - "os.kill(pid, 0) for PID existence check; PermissionError on Windows treated as 'running' since we lack signal rights but process exists"
  - "Scheduler daemon logs to logs/scheduler.log via RotatingFileHandler (5MB, 3 backups) to avoid mixing with one-off CLI run logs"
  - "start_detached passes SCOUT_RUN_INTERVAL via env var copy to child process for correct interval propagation"

patterns-established:
  - "Daemon PID file at data/scheduler.pid — always check is_process_running before treating PID as live"
  - "Scheduler subgroup registered as @cli.group('scheduler') nested under existing cli group"

requirements-completed: [CLI-03]

duration: 6min
completed: 2026-03-29
---

# Phase 4 Plan 02: Scheduler Daemon and Telegram Setup Wizard Summary

**APScheduler 3.x BlockingScheduler daemon with PID file management and stale detection, plus interactive Telegram bot wizard that validates token via API and persists credentials to .env**

## Performance

- **Duration:** ~6 min
- **Started:** 2026-03-29T07:56:09Z
- **Completed:** 2026-03-29T08:02:00Z
- **Tasks:** 2
- **Files modified:** 5

## Accomplishments
- APScheduler 3.11.2 daemon running immediately on start, then on configurable interval (default 6h); foreground blocking and background detached modes
- PID file at data/scheduler.pid with stale PID detection via os.kill(pid, 0) — cleans up transparently before restart
- Daemon logs to logs/scheduler.log (RotatingFileHandler, 5MB/3 backups) isolated from one-off CLI logs
- Telegram setup wizard validates token via getMe API, auto-detects chat ID from /start updates, sends test message, persists to .env via set_key()
- `scout scheduler start [-d]`, `stop`, `status` subcommands and `scout setup-telegram` registered on CLI group

## Task Commits

1. **Task 1: Create scheduler daemon and Telegram setup wizard modules** - `1a41467` (feat)
2. **Task 2: Register scheduler subgroup and setup-telegram command** - `37cf57e` (feat)

**Plan metadata:** (docs commit below)

## Files Created/Modified
- `scout/cli/scheduler.py` — APScheduler BlockingScheduler daemon with PID file management, stale PID detection, foreground/background modes, separate log setup
- `scout/cli/telegram_setup.py` — Async wizard: validate_telegram_token, send_test_message, auto_detect_chat_id, run_setup_wizard with .env persistence
- `scout/cli/bridge.py` — Added scheduler subgroup (start/stop/status), setup-telegram command, and missing os import
- `scripts/setup_telegram.py` — Thin subprocess wrapper delegating to `scout setup-telegram`
- `pyproject.toml` — apscheduler>=3.10,<4.0 dependency added
- `.env.example` — Added SCOUT_RUN_INTERVAL=6 with comment

## Decisions Made
- APScheduler pinned `<4.0` to avoid breaking 4.x alpha API changes (per research pitfall #1)
- `_run_daily_sync` uses `asyncio.run()` — creates a fresh event loop per APScheduler thread invocation, which is the correct pattern for async code called from sync threads
- `os.kill(pid, 0)` for existence check; `PermissionError` on Windows means process is alive (no signal permission, but exists)
- `start_detached` passes `SCOUT_RUN_INTERVAL` via `env=os.environ.copy()` to the child process so it inherits the correct interval

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing Critical] Added os import to bridge.py**
- **Found during:** Task 2 (adding scheduler_start command)
- **Issue:** `os.environ.get("SCOUT_RUN_INTERVAL", "6")` in scheduler_start required `import os` which was missing from bridge.py
- **Fix:** Added `import os` to the existing import block
- **Files modified:** scout/cli/bridge.py
- **Verification:** `scout scheduler start --help` imports without error
- **Committed in:** 37cf57e (Task 2 commit)

---

**Total deviations:** 1 auto-fixed (1 missing import)
**Impact on plan:** Trivial one-liner fix. No scope creep.

## Issues Encountered
None — plan executed cleanly with one minor missing import auto-fix.

## User Setup Required

External Telegram credentials require manual configuration. The `scout setup-telegram` wizard handles this interactively:

1. Run `scout setup-telegram` (or `python scripts/setup_telegram.py`)
2. Enter your bot token from BotFather (`/newbot` on Telegram)
3. Send `/start` to your bot, then let the wizard auto-detect your chat ID
4. Wizard sends a test message and saves `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` to `.env`

Environment variables (see `.env.example`):
- `TELEGRAM_BOT_TOKEN` — from BotFather `/newbot`
- `TELEGRAM_CHAT_ID` — auto-detected by wizard after sending `/start` to bot
- `SCOUT_RUN_INTERVAL` — scheduler interval in hours (default: 6)

## Next Phase Readiness
- CLI surface is complete: all daily pipeline commands, scheduler daemon, and Telegram setup wizard
- Phase 5 (Telegram notifications) can use TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID from .env configured by setup wizard
- Scheduler provides unattended pipeline execution; Phase 5 notifications will integrate via the existing daily pipeline stub

---
*Phase: 04-cli-and-scheduler*
*Completed: 2026-03-29*
