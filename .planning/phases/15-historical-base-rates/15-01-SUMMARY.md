---
phase: 15-historical-base-rates
plan: "01"
subsystem: base-rates
tags: [calibration, sqlite, gamma-api, cli, tdd]
dependency_graph:
  requires: []
  provides: [base_rates_module, calibration_db, get_base_rate_api]
  affects: [phase-16-fair-value]
tech_stack:
  added: []
  patterns:
    - events-endpoint tag filtering for resolved market collection
    - outcomePrices settlement detection (>=0.99 YES, <=0.01 NO)
    - lastTradePrice as pre-settlement probability proxy
    - INSERT OR IGNORE for idempotent SQLite storage
    - _fetch_resolved_page returns None sentinel for end-of-pagination
key_files:
  created:
    - scout/base_rates.py
    - tests/test_base_rates.py
  modified: []
decisions:
  - Use /events endpoint (not /markets) — /markets closed=true doesn't return category data
  - Tag-based politics filtering because category field is absent in newer events
  - lastTradePrice as pre-settlement price proxy (skip if == 0.0, pre-CLOB era)
  - Return None (not []) from _fetch_resolved_page to signal end of pagination
  - outcomePrices injected with lastTradePrice values so Market.tokens stores real price
metrics:
  duration: 22 min
  completed: "2026-03-31T11:53:34Z"
  tasks_completed: 2
  files_created: 2
  tests: 27
---

# Phase 15 Plan 01: Historical Base Rates Summary

Historical base rates module built: resolves politics/geopolitics markets collected from Polymarket Gamma API via events endpoint with tag filtering, stored idempotently in SQLite, with 8-bucket calibration table and Phase 16 consumption API.

## What Was Built

### scout/base_rates.py (422 lines)

**Dataclasses:**
- `ResolvedMarket` — condition_id, question, final_resolution (YES/NO), last_traded_price, category, end_date, collected_at
- `BaseBucket` — lower, upper, label, count, yes_count, yes_rate

**SQLite layer:**
- `_get_db(db_path=None)` — WAL mode, auto-creates `resolved_markets` table
- Default path: `data/calibration.db` (auto-creates data/ dir)

**API collection:**
- `_fetch_resolved_page(http, offset, limit)` — fetches `/events?closed=true`, filters by politics tags, returns `list[Market] | None` (None = end of pagination)
- `collect_resolved_markets(db_path, max_pages, conn)` — paginates, inserts with `INSERT OR IGNORE`

**Calibration:**
- `compute_base_rate_table(db_path, conn)` — returns 8 `BaseBucket` objects (10-20% through 80-90%)
- `get_base_rate(price, db_path, conn)` — returns `(yes_rate, sample_count)` for Phase 16

**CLI:**
- `py -m scout.base_rates collect [--max-pages N]` — fetch and store resolved markets
- `py -m scout.base_rates show` — Rich table with bucket data, N>5 highlighted green

### tests/test_base_rates.py (556 lines, 27 tests)

Covers: dataclass fields/types/instantiation, DB creation, WAL mode, collection filtering, category filtering, idempotency, events endpoint mock, 8-bucket structure, YES rate computation, boundary conditions, get_base_rate lookup.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Gamma API /markets endpoint doesn't expose category for closed markets**

- **Found during:** Task 1 integration testing (CLI collect returned 0 markets)
- **Issue:** The plan specified `/markets?closed=true` with `category` filter. In practice, the closed Gamma markets API returns no `category` field and no `winnerOutcome` field. Resolution is in `outcomePrices` (near 0 or 1), and politics categorization is in `tags` on the `/events` endpoint.
- **Fix:** Switched to `/events?closed=true` with tag-label filtering. Resolution detected by `outcomePrices[0] >= 0.99` (YES) or `<= 0.01` (NO). `lastTradePrice` used as pre-settlement price proxy (skip if exactly 0.0, pre-CLOB era).
- **Files modified:** scout/base_rates.py, tests/test_base_rates.py
- **Commits:** 8fec341

**2. [Rule 1 - Bug] Test type hint comparison used string annotation vs type object**

- **Found during:** Task 1 RED phase (test_field_types failed)
- **Issue:** `from __future__ import annotations` causes all field type annotations to be strings at runtime. `f.type == str` would fail; need `typing.get_type_hints()`.
- **Fix:** Used `typing.get_type_hints(ResolvedMarket)` in the type test.
- **Files modified:** tests/test_base_rates.py
- **Commit:** 6f84828

**3. [Rule 1 - Bug] Pagination stop sentinel needed explicit None (not empty list)**

- **Found during:** Task 1 — `collect_resolved_markets` couldn't distinguish "no politics markets on this page" from "no more pages"
- **Fix:** Changed `_fetch_resolved_page` to return `None` when raw events page is empty (end of pagination) vs `[]` when page had events but none matched politics filter.
- **Files modified:** scout/base_rates.py, tests/test_base_rates.py
- **Commit:** 8fec341

## Data Reality

- **Total collected:** 9,026 resolved politics/geopolitics markets
- **In calibration range (10-90%):** 18 markets
- **Bucket with N > 5:** 10-20% bucket (6 markets, 0% YES rate)
- **Constraint:** Most Polymarket resolved markets have `lastTradePrice == 0` (pre-CLOB era or settled at boundary). Only markets where `lastTradePrice > 0.0` are stored. Historical price series not available via API.

## CLI Verification

```
py -m scout.base_rates collect --max-pages 200  # → Collected 9026 new resolved markets
py -m scout.base_rates collect --max-pages 5    # → Collected 0 new (idempotent)
py -m scout.base_rates show                     # → Rich table with 8 buckets, 10-20% has 6 markets
```

## Self-Check: PASSED

- scout/base_rates.py: FOUND
- tests/test_base_rates.py: FOUND
- Commit d8cbea5 (test RED): FOUND
- Commit 6f84828 (feat GREEN): FOUND
- Commit 2fd8ef8 (fix lint): FOUND
- Commit 8fec341 (fix API): FOUND
