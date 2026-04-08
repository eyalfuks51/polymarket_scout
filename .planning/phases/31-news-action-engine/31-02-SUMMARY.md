---
phase: 31-news-action-engine
plan: "02"
subsystem: news-action-execution
tags: [news, reeval, action-engine, db-migration, telegram, cli, paper-trade]
dependency_graph:
  requires:
    - scout/news_reeval.py (ReEvalResult, reeval_on_news — plan 31-01)
    - scout/news_checker.py (check_news_for_trade)
    - scout/db/models.py (PaperTradeLogRow)
    - scout/notifications/telegram.py (TelegramNotifier)
    - scout/cli/bridge.py (cli group)
  provides:
    - execute_reeval_action() in scout/news_reeval.py
    - format_news_action_alert() + send_news_action_alert() in TelegramNotifier
    - reeval-news CLI command (market_id + --dry-run)
    - paper-digest --compare-exit flag + _compare_exit_pnl() helper
    - DB migration: early_exit, exit_reason, exit_price columns on paper_trade_logs
  affects:
    - paper-digest output (extended with compare-exit)
    - paper_trade_logs table schema (3 new nullable columns)
tech_stack:
  added: []
  patterns:
    - SQLAlchemy Inspector-based additive column migration (same pattern as domain_label + MTM migrations)
    - Click is_flag option for feature-flagged CLI output
    - Rich Table for side-by-side P&L comparison
    - getattr duck-typing for send_news_action_alert (avoids circular import)
key_files:
  created: []
  modified:
    - scout/db/models.py
    - scout/db/engine.py
    - scout/news_reeval.py
    - scout/notifications/telegram.py
    - scout/cli/bridge.py
decisions:
  - "Migration uses SQLAlchemy Inspector (sa_inspect) consistent with existing migrations, not raw sqlite3 conn"
  - "send_news_action_alert uses getattr duck-typing on result object to avoid circular import of ReEvalResult"
  - "reeval-news CLI async helper (_reeval_news_async) defined at module level to follow existing news-check pattern"
  - "_compare_exit_pnl runs inside the paper-digest session context, before the session.close() call"
metrics:
  duration: 18 min
  completed_date: "2026-04-08"
  tasks_completed: 2
  files_created: 0
  files_modified: 5
---

# Phase 31 Plan 02: Action Execution Engine Summary

**One-liner:** Wires ReEvalResult into DB writes (ADD inserts new trade, EXIT marks early_exit+pnl), Telegram HTML alert, `scout reeval-news` CLI command, and `paper-digest --compare-exit` P&L comparison table.

## What Was Built

### DB Schema Migration (scout/db/models.py + scout/db/engine.py)

Three nullable columns added to `PaperTradeLogRow`:
- `early_exit: Mapped[bool | None]` — True when trade is closed early via news signal
- `exit_reason: Mapped[str | None]` — "news_stop_loss" | "news_take_profit"
- `exit_price: Mapped[float | None]` — market price at the time of early exit

Migration function `_migrate_paper_trade_logs_early_exit()` added to `engine.py` using the same SQLAlchemy Inspector pattern as existing migrations. Runs automatically on every startup (guarded by `_migrations_applied` flag).

### execute_reeval_action() (scout/news_reeval.py)

Closes the loop between ReEvalResult decision and database state:

| Action | DB Effect |
|--------|-----------|
| HOLD | No writes |
| ADD | Insert new PaperTradeLogRow at current_price, quarter-Kelly stake on updated edge (capped at 5% bankroll) |
| EXIT | Set early_exit=True, exit_reason, exit_price, compute pnl (YES: stake*(price/entry-1), NO: stake*(1-price/entry)), set actual_outcome, resolved_at |

### Telegram Alert (scout/notifications/telegram.py)

Two new methods on TelegramNotifier:
- `format_news_action_alert()` — HTML formatter with market question, original/updated fair value, delta, action label, optional exit reason
- `send_news_action_alert()` — async send method with non-fatal error handling; uses `getattr` duck-typing on result to avoid circular imports

### reeval-news CLI (scout/cli/bridge.py)

`scout reeval-news <market_id> [--dry-run]` runs the full pipeline:
1. Look up open trade by condition_id
2. Fetch fresh news via `check_news_for_trade()`
3. Skip if not material (prints shift estimate)
4. Run Bear/Bull mini-debate via `reeval_on_news()`
5. Print action, fair values, delta, reasoning
6. If not dry-run: execute DB action + send Telegram alert

### paper-digest --compare-exit (scout/cli/bridge.py)

`scout paper-digest --compare-exit` appends a Rich Table comparing:
- Early-exit (news-driven) trades: count, avg P&L, win rate
- Hold-to-resolution trades: count, avg P&L, win rate

## Deviations from Plan

### Auto-fix: Used SQLAlchemy Inspector instead of raw sqlite3 for migration

**Found during:** Task 1

**Issue:** Plan suggested using `sqlite3.connect()` directly, but the existing migration pattern in `engine.py` uses `sa_inspect(conn)` on the SQLAlchemy connection object — consistent, uses the same connection pool, no separate connection opened.

**Fix:** Implemented `_migrate_paper_trade_logs_early_exit()` using `sa_inspect(conn)` + `conn.execute(text(...))` to match the existing `_migrate_paper_trade_logs_mtm` pattern exactly.

**Files modified:** `scout/db/engine.py`

**Commit:** 49fcda4

### Auto-fix: send_news_action_alert uses getattr duck-typing

**Found during:** Task 2

**Issue:** Plan called for `self._send()` (which doesn't exist — the internal method is `_send_message`). Also, typing `result: "ReEvalResult"` would require a forward reference import that risks circular imports.

**Fix:** Used `getattr(result, "field", default)` pattern and `await self._send_message(msg)` to match the existing pattern in `send_v2_signal`.

**Files modified:** `scout/notifications/telegram.py`

**Commit:** adda3e4

## Self-Check: PASSED

Files modified exist:
- `scout/db/models.py` — FOUND (early_exit, exit_reason, exit_price columns verified)
- `scout/db/engine.py` — FOUND (_migrate_paper_trade_logs_early_exit added)
- `scout/news_reeval.py` — FOUND (execute_reeval_action importable)
- `scout/notifications/telegram.py` — FOUND (format_news_action_alert verified)
- `scout/cli/bridge.py` — FOUND (reeval-news + paper-digest --compare-exit verified)

Commits exist:
- `49fcda4` — feat(31-02): DB schema migration + execute_reeval_action()
- `adda3e4` — feat(31-02): Telegram news alert + reeval-news CLI + paper-digest --compare-exit

All 9 test_news_reeval.py tests pass. format_news_action_alert returns correct HTML. CLI --help verified for both new commands.
