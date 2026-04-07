---
phase: 29-v2-0-portfolio-management
plan: "02"
subsystem: notifications
tags: [telegram, cli, paper-trading, portfolio, mtm, digest]

# Dependency graph
requires:
  - phase: 29-v2-0-portfolio-management
    plan: "01"
    provides: run_mtm() coroutine, PortfolioSnapshotRow, scout paper-mtm CLI command
provides:
  - TelegramNotifier.format_portfolio_digest(): HTML-formatted v2.0 paper portfolio summary
  - TelegramNotifier.send_portfolio_digest(): async Telegram send of portfolio digest
  - scout paper-digest CLI command: instant read-only console portfolio summary from SQLite
  - scout paper-mtm: now sends Telegram digest automatically after each MTM run
affects:
  - cron/scheduler setup (paper-mtm now has Telegram side-effect when configured)
  - future dashboard (digest format baseline for v2.0 portfolio display)

# Tech tracking
tech-stack:
  added: []
  patterns:
    - Portfolio digest follows send_daily_digest pattern: format_*() formatting helper + send_*() async method
    - Telegram send wired into CLI command via local import + get_settings() guard (lazy, no token required for basic usage)
    - paper-digest: read-only CLI using ORM .first() on PortfolioSnapshotRow ordered by snapshot_at desc

key-files:
  created: []
  modified:
    - scout/notifications/telegram.py
    - scout/cli/bridge.py

key-decisions:
  - "ROI in portfolio digest = realized_pnl / 1000.0 (BANKROLL constant = 1000, v2.0 starting balance)"
  - "paper-digest makes NO network calls — pure SQLite read; paper-mtm handles all live price fetching"
  - "Telegram import in paper-mtm is deferred (local import inside if-block) so unconfigured users have zero overhead"

patterns-established:
  - "Telegram digest pattern: format_portfolio_digest() + send_portfolio_digest() mirrors existing send_daily_digest"
  - "CLI read-only command pattern: query latest snapshot + pending count, print 6 metrics, warn when no snapshot"

requirements-completed: [PORT-05, PORT-06]

# Metrics
duration: 5min
completed: 2026-04-08
---

# Phase 29 Plan 02: Portfolio Digest Summary

**Telegram portfolio digest and console summary for v2.0 paper trades: send_portfolio_digest() on TelegramNotifier + scout paper-digest command + automatic Telegram send after each paper-mtm run**

## Performance

- **Duration:** ~5 min
- **Started:** 2026-04-08T00:00:00Z
- **Completed:** 2026-04-08T00:05:00Z
- **Tasks:** 2
- **Files modified:** 2

## Accomplishments
- Added `format_portfolio_digest()` and `send_portfolio_digest()` to `TelegramNotifier`, following the exact same pattern as `send_daily_digest`; HTML message includes open trades, balance, unrealized P&L, realized P&L, ROI (realized/1000), and win rate
- Wired Telegram send into `paper-mtm` via `get_settings()` guard — zero overhead when unconfigured; prints confirmation or warning to console
- Implemented `scout paper-digest` as a read-only SQLite command that queries the latest `PortfolioSnapshotRow` and live `get_pending_trades()` count, printing 6 portfolio metrics instantly with no network calls

## Task Commits

Each task was committed atomically:

1. **Task 1: Add format_portfolio_digest() and send_portfolio_digest() to TelegramNotifier** - `724b202` (feat)
2. **Task 2: Wire Telegram into paper-mtm + add scout paper-digest CLI command** - `1553108` (feat)

**Plan metadata:** (docs commit below)

## Files Created/Modified
- `scout/notifications/telegram.py` - Added `format_portfolio_digest()` formatting method and `send_portfolio_digest()` async send method; added `_BANKROLL = 1000.0` class constant
- `scout/cli/bridge.py` - Wired Telegram digest send into `paper-mtm` command; added `paper-digest` Click command with read-only SQLite portfolio summary

## Decisions Made
- ROI calculated as `realized_pnl / 1000.0` (BANKROLL constant = 1000, the v2.0 paper trading starting balance)
- `paper-digest` makes no network calls — pure SQLite read for instant output without credentials
- Telegram import in `paper-mtm` is a deferred local import inside the `if settings.telegram_bot_token` guard, so unconfigured users have zero import overhead

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

Optional: Set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` environment variables to enable automatic Telegram digest after each `scout paper-mtm` run. Not required — both commands work without Telegram configured.

## Next Phase Readiness
- Phase 29 complete: all PORT requirements (PORT-01 through PORT-06) delivered
- `scout paper-digest` provides instant portfolio check without running a full MTM cycle
- `scout paper-mtm` now self-reports to Telegram when credentials are present — ready for cron/scheduler integration

---
*Phase: 29-v2-0-portfolio-management*
*Completed: 2026-04-08*
