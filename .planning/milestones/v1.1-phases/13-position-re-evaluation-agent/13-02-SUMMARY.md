---
phase: 13-position-re-evaluation-agent
plan: "02"
subsystem: notifications, cli
tags: [telegram, cli, click, reeval, alerts, asyncio]

requires:
  - phase: 13-position-re-evaluation-agent plan 01
    provides: PositionReEvaluator, ReevalResult dataclass, evaluate_all_open, evaluate_position

provides:
  - TelegramNotifier.format_reeval_alert_message: HTML alert formatting for probability shifts
  - TelegramNotifier.send_reeval_alert: async alert send with non-fatal error handling
  - evaluate_all_open(notifier=None): optional Telegram integration, material-change-only alerting
  - scout reeval: independent CLI command for re-evaluation agent

affects:
  - any phase extending CLI commands
  - any phase building on re-evaluation alerting

tech-stack:
  added: []
  patterns:
    - "Notifier passed as optional parameter to async workers — no global state, fully testable"
    - "Alert failures are non-fatal: try/except in loop, log at WARNING, continue processing"
    - "CLI async helper pattern: _reeval_async() + asyncio.run() in Click command body"

key-files:
  created: []
  modified:
    - scout/notifications/telegram.py
    - scout/analysis/reeval.py
    - scout/cli/bridge.py
    - tests/test_telegram_notifier.py
    - tests/test_reeval.py

key-decisions:
  - "TelegramNotifier passed as optional parameter to evaluate_all_open (not stored on evaluator) — keeps notifier optional, no Telegram config = no alerts, no crash"
  - "Alert failure wrapped in try/except inside evaluate_all_open loop — non-fatal, logged at WARNING, evaluation results still returned"
  - "scout reeval is a top-level CLI command, not a subcommand — parallel with run-daily, not embedded in it"

patterns-established:
  - "Optional notifier injection: pass notifier=None to workers; callers create and close notifier around the call"
  - "Non-fatal alert pattern: try/except with logger.warning around each await notifier.send_*() call"

requirements-completed: [INTL-02]

duration: 4min
completed: 2026-03-30
---

# Phase 13 Plan 02: Telegram Alerts + CLI Entry Point Summary

**Telegram reeval alerts wired into evaluate_all_open (material-change-only) and `scout reeval` registered as independent CLI command separate from daily pipeline**

## Performance

- **Duration:** ~4 min
- **Started:** 2026-03-30T13:22:53Z
- **Completed:** 2026-03-30T13:26:32Z
- **Tasks:** 2
- **Files modified:** 5

## Accomplishments
- Added `format_reeval_alert_message` and `send_reeval_alert` to TelegramNotifier following existing send_recommendation pattern
- Updated `evaluate_all_open` to accept optional `notifier` parameter; sends alert only for material changes (>10pp); alert failures are non-fatal
- Added `scout reeval` CLI command that runs independently from `run-daily`, with per-position output for material changes
- 6 new tests covering alert formatting, send/no-send behavior, non-configured notifier, and non-fatal failure handling

## Task Commits

Each task was committed atomically:

1. **Task 1: Add Telegram reeval alert and wire into re-evaluation flow** - `b8f56f2` (feat)
2. **Task 2: Add `scout reeval` CLI command** - `62c09df` (feat)

**Plan metadata:** (docs commit — see below)

_Note: Task 1 used TDD (RED then GREEN); all 25 tests pass._

## Files Created/Modified
- `scout/notifications/telegram.py` - Added format_reeval_alert_message + send_reeval_alert methods
- `scout/analysis/reeval.py` - Updated evaluate_all_open signature to accept optional notifier; wired alert for material changes
- `scout/cli/bridge.py` - Added _reeval_async() helper and reeval Click command
- `tests/test_telegram_notifier.py` - 4 new tests for reeval alert formatting and send behavior
- `tests/test_reeval.py` - 3 new tests for notification integration in evaluate_all_open

## Decisions Made
- TelegramNotifier passed as optional parameter to evaluate_all_open (not stored on evaluator instance) — keeps notifier optional, no Telegram config = no crash
- Alert failure wrapped in try/except inside evaluate_all_open loop — non-fatal, evaluation results always returned
- `scout reeval` is a top-level CLI command, not embedded in `run-daily`, ensuring true process independence

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
None.

## User Setup Required
None - no external service configuration required. Telegram is optional; if TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set, alerts are sent automatically.

## Next Phase Readiness
- Phase 13 position re-evaluation agent is complete (both plans 01 and 02 done)
- `scout reeval` can be scheduled independently (e.g., added to scheduler alongside run-daily)
- Material change alerts deliver question, old/new probability, shift pp, and news summary via Telegram

---
*Phase: 13-position-re-evaluation-agent*
*Completed: 2026-03-30*
