---
phase: 28-paper-trade-dashboard
plan: "01"
subsystem: api, db
tags: [paper-trades, api, sqlite-migration, fastapi, domain-label]
dependency_graph:
  requires: []
  provides: [GET /api/paper-trades, GET /api/paper-trades/stats, domain_label column]
  affects: [scout/db/models.py, scout/db/engine.py, scout/paper_trader.py, scout/api/routes.py]
tech_stack:
  added: []
  patterns: [SQLite ALTER TABLE migration guard, computed Pydantic field via manual construction, process-level migration sentinel]
key_files:
  created: []
  modified:
    - scout/db/models.py
    - scout/db/engine.py
    - scout/paper_trader.py
    - scout/api/routes.py
decisions:
  - Migration runs in get_session() with process-level guard (_migrations_applied flag) to avoid per-request overhead
  - PaperTradeOut.status is computed in helper function, not stored in DB or declared as Pydantic computed field
  - _migrate_paper_trade_logs moved above get_session() to maintain definition order
metrics:
  duration_minutes: 7
  completed_date: "2026-04-07"
  tasks_completed: 2
  files_modified: 4
---

# Phase 28 Plan 01: Paper Trade API Backend Summary

**One-liner:** Added domain_label to paper_trade_logs schema with auto-migration and exposed GET /paper-trades + GET /paper-trades/stats FastAPI endpoints for the React dashboard.

## Tasks Completed

| # | Task | Commit | Key Files |
|---|------|--------|-----------|
| 1 | Add domain_label to PaperTradeLogRow and log_buy_signal | 75bd5c2 | scout/db/models.py, scout/db/engine.py, scout/paper_trader.py |
| 2 | Add GET /paper-trades and GET /paper-trades/stats endpoints | 931da93 | scout/api/routes.py, scout/db/engine.py |

## What Was Built

### DB Schema Change
`PaperTradeLogRow` now has a `domain_label` column (`TEXT NOT NULL DEFAULT 'General'`). Existing databases are upgraded automatically via `_migrate_paper_trade_logs()` which runs once per process via a module-level sentinel flag.

### paper_trader.py
`log_buy_signal()` now calls `get_domain_profile(market.category or "").display_name` and passes the result into the `PaperTradeLogRow` constructor.

### New API Endpoints
- `GET /api/paper-trades` — returns `PaperTradeOut[]` with all paper trade fields plus computed `status` ("open"/"resolved"). Filterable by `?domain=` and `?status=open|resolved`.
- `GET /api/paper-trades/stats` — returns `PaperTradesStatsOut` with:
  - KPIs: `win_rate`, `total_roi`, `total_pnl`, `open_count`
  - `per_domain[]`: `domain_label`, `trade_count`, `win_rate`, `avg_edge`, `brier_score`
  - `calibration_scatter[]`: `predicted`, `actual` for each resolved trade

## Verification

All three endpoints returned valid JSON with real data from the existing database (5 open trades, all `domain_label="General"` since they predated the migration):

```
GET /api/paper-trades → [{id, condition_id, domain_label, status, ...}, ...]
GET /api/paper-trades/stats → {win_rate:0, open_count:5, per_domain:[{domain_label:"General",...}], calibration_scatter:[]}
GET /api/paper-trades?status=open → [5 open trades]
```

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Migration not wired to API request path**
- **Found during:** Task 2 verification (server test)
- **Issue:** `get_session()` calls `create_all` but not the migration helper, so existing DBs with `paper_trade_logs` table but no `domain_label` column threw `OperationalError: no such column`.
- **Fix:** Added `_run_migrations()` with `_migrations_applied` process-level guard into `get_session()`. Reordered `_migrate_paper_trade_logs` to appear before `get_session()` in `engine.py`.
- **Files modified:** `scout/db/engine.py`
- **Commit:** 931da93 (bundled with Task 2)

## Self-Check: PASSED

All files confirmed present. Both task commits verified in git log.
- FOUND: scout/db/models.py
- FOUND: scout/db/engine.py
- FOUND: scout/paper_trader.py
- FOUND: scout/api/routes.py
- FOUND: .planning/phases/28-paper-trade-dashboard/28-01-SUMMARY.md
- FOUND: commit 75bd5c2 (Task 1)
- FOUND: commit 931da93 (Task 2)
