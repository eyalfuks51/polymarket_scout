---
phase: 05-telegram-notifications
plan: 01
subsystem: notifications
tags: [telegram, httpx, async, notifications, pipeline]

# Dependency graph
requires:
  - phase: 04-cli-and-scheduler
    provides: daily pipeline orchestrator (daily.py) with Stage 2 trades and Stage 3 portfolio snapshot
  - phase: 03-paper-trading-engine
    provides: PortfolioSnapshotRow with open_positions, roi, win_rate fields
  - phase: 01-foundation
    provides: Settings dataclass with telegram_bot_token and telegram_chat_id env vars
provides:
  - TelegramNotifier class with send_recommendation, send_daily_digest, format_* methods
  - Notification wiring in daily.py Stage 2 (per-trade alerts) and Stage 4 (daily digest)
  - Stats enrichment with open_positions, roi, win_rate from PortfolioSnapshotRow
affects: [06-fastapi, future phases using TelegramNotifier]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Lazy httpx.AsyncClient creation via _get_client() to avoid client creation overhead when unconfigured"
    - "Fire-and-forget notification pattern: all exceptions caught at WARNING level, pipeline never fails"
    - "Configured-guard pattern: _configured property checks both token and chat_id before any HTTP call"

key-files:
  created:
    - scout/notifications/__init__.py
    - scout/notifications/telegram.py
    - tests/test_telegram_notifier.py
  modified:
    - scout/cli/daily.py

key-decisions:
  - "TelegramNotifier uses lazy httpx.AsyncClient (created on first send) to avoid resource waste when unconfigured"
  - "Stats enriched with open_positions/roi/win_rate after Stage 3 snapshot; fallback to 0/0.0/0.0 in Stage 3 except block"
  - "total_pnl computed as balance - 200.0 (starting balance constant) inside TelegramNotifier.format_daily_digest"

patterns-established:
  - "Notification pattern: try/finally with notifier.close() ensures httpx client cleanup even on error"
  - "Stage 4 wraps _send_notifications in try/except — all notification failures are non-fatal to the pipeline"

requirements-completed: [NOTIF-01, NOTIF-02]

# Metrics
duration: 4min
completed: 2026-03-29
---

# Phase 5 Plan 01: Telegram Notifications Summary

**TelegramNotifier class with HTML-formatted recommendation alerts and daily digest, wired into the daily pipeline via httpx with full error resilience**

## Performance

- **Duration:** 4 min
- **Started:** 2026-03-29T08:37:19Z
- **Completed:** 2026-03-29T08:41:16Z
- **Tasks:** 2
- **Files modified:** 4

## Accomplishments
- Created TelegramNotifier with send_recommendation, send_daily_digest, and _send_message methods
- All Telegram failures caught at WARNING level — the pipeline never crashes due to notification errors
- Wired TelegramNotifier into daily.py: Stage 2 sends per-trade alerts, Stage 4 sends daily digest
- Enriched stats dict with open_positions, roi, win_rate from PortfolioSnapshotRow after Stage 3
- 7 unit tests covering message formatting, error paths, HTTP error handling, and unconfigured behavior

## Task Commits

Each task was committed atomically:

1. **Task 1: Create TelegramNotifier with message formatting and error resilience** - `926171a` (feat)
2. **Task 2: Wire TelegramNotifier into the daily pipeline** - `e31ecc9` (feat)

**Plan metadata:** TBD (docs: complete plan)

_Note: Task 1 followed TDD pattern (tests written first, then implementation)_

## Files Created/Modified
- `scout/notifications/__init__.py` - Package init re-exporting TelegramNotifier
- `scout/notifications/telegram.py` - TelegramNotifier class with send_recommendation, send_daily_digest, _send_message, close methods
- `tests/test_telegram_notifier.py` - 7 unit tests for formatting and error resilience
- `scout/cli/daily.py` - Replaced _send_notifications stub; added Stage 2 alerts; enriched stats with snapshot fields

## Decisions Made
- Used lazy httpx.AsyncClient creation (_get_client) so no resources are wasted when Telegram is unconfigured
- Stats enrichment happens after Stage 3 final_snapshot; if Stage 3 fails, fallback values (0/0.0/0.0) are set in the except block so the digest never crashes with KeyError
- total_pnl computed inside TelegramNotifier as balance - 200.0 (starting balance) — keeps the notifier self-contained without needing additional DB queries

## Deviations from Plan
None - plan executed exactly as written.

## Issues Encountered
- pytest was not installed in the project venv — installed via `uv pip install pytest pytest-asyncio` before running tests. Not a code issue.

## User Setup Required
None - no external service configuration required. Telegram credentials are read from TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID environment variables; if absent, notifications are silently skipped.

## Next Phase Readiness
- TelegramNotifier is importable from scout.notifications.telegram for use in Phase 6 (FastAPI) if needed
- Daily pipeline now sends Telegram notifications in production when credentials are configured
- No blockers for Phase 6 (FastAPI dashboard)

---
*Phase: 05-telegram-notifications*
*Completed: 2026-03-29*
