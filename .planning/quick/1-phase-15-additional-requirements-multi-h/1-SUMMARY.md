---
phase: 15-historical-base-rates-v2
plan: "01"
subsystem: base_rates, fair_value, calibration
tags: [multi-horizon, calibration, base-rates, clob-api, sqlite-migration]
dependency_graph:
  requires: [scout/base_rates.py, scout/fair_value.py]
  provides: [multi-horizon calibration, horizon-aware fair value]
  affects: [scout/base_rates.py, scout/fair_value.py, tests/test_base_rates.py, tests/test_fair_value.py]
tech_stack:
  added: [polymarket-apis (0.5.5, installed for research, CLOB API used directly via httpx)]
  patterns: [idempotent SQLite ALTER TABLE migration, CLOB /prices-history endpoint, forward-looking market_snapshots table]
key_files:
  created: []
  modified:
    - scout/base_rates.py
    - scout/fair_value.py
    - tests/test_base_rates.py
    - tests/test_fair_value.py
decisions:
  - "CLOB /prices-history endpoint is publicly accessible (no auth) — use httpx directly, not polymarket-apis SDK (requires private key)"
  - "Store clob_token_id from clobTokenIds[0] (YES token) alongside each resolved market for future price history fetching"
  - "market_snapshots table enables forward-looking collection: weekly runs snapshot open market prices; horizon prices computed from snapshots when markets resolve"
  - "horizon=None default preserves full backwards compatibility with last_traded_price calibration"
  - "Backfill is opt-in via --backfill-prices CLI flag; not automatic during collect (adds ~1s per market)"
metrics:
  duration: "~30 minutes"
  completed_date: "2026-03-31"
  tasks_completed: 2
  tests_added: 30
  files_modified: 4
---

# Phase 15 Plan 01 (Quick): Multi-Horizon Base Rates Summary

Multi-horizon calibration for politics markets: separate calibration curves at 7d, 14d, 30d, 60d before resolution, using Polymarket CLOB /prices-history endpoint with forward-looking market_snapshots fallback.

## What Was Built

### Task 1: DB Schema + Multi-Horizon Collection

Extended `scout/base_rates.py` with:

- **4 new DB columns** via idempotent migration: `price_at_7d`, `price_at_14d`, `price_at_30d`, `price_at_60d` (all REAL, nullable)
- **`clob_token_id` column** to store the YES CLOB token ID for price history fetching
- **`market_snapshots` table** (`condition_id`, `snapshot_date`, `yes_price`) for forward-looking collection of open market prices
- **`_fetch_horizon_price()`**: hits Polymarket CLOB `/prices-history` endpoint with a 1-day window around the target timestamp (24h ± centered on `end_date - horizon_days`)
- **`_fetch_all_horizon_prices()`**: fetches all 4 horizons with 0.2s rate limiting between calls
- **`backfill_horizon_prices()`**: updates existing rows that have `clob_token_id` + `end_date` but NULL horizon prices
- Updated `collect_resolved_markets()` to store `clob_token_id` and accept `fetch_horizon_prices=False` flag
- Added `--backfill-prices` CLI flag to `collect` command
- 21 new tests covering migration, horizon storage, NULL handling, and backfill

**Data source decision (documented in code):** The CLOB `/prices-history` endpoint is the primary source. It requires a CLOB token ID (not condition_id) and returns candles in up to 15-day windows. For our use case (one price per horizon, not continuous history), a single 24-hour window centered on the target date is sufficient. No auth required for read-only price queries.

### Task 2: Horizon-Aware Calibration + Fair Value Integration

Extended calibration functions and fair value engine with:

- **`compute_base_rate_table(horizon=None)`**: `horizon=None` uses `last_traded_price` (backwards compat); `horizon=7/14/30/60` uses corresponding `price_at_Xd` column with automatic NULL filtering via SQL `WHERE price_at_Xd IS NOT NULL`
- **`get_base_rate(price, horizon=None)`**: passes horizon through to `compute_base_rate_table`
- **`ValueError`** raised for invalid horizon values (not in {7, 14, 30, 60})
- **CLI `show` command** updated with `--horizon` option (`all|7|14|30|60`); default `all` shows 5 tables (last-traded + 4 horizons) with per-table sample counts
- **`compute_fair_value(horizon=None)`**: passes horizon to `get_base_rate`; `confidence_note` now includes "at X days before resolution" when horizon is specified
- 9 new tests in `test_fair_value.py` covering horizon passthrough, confidence note formatting, and backwards compatibility

## Test Results

```
78 passed in 2.45s
```

- 48 tests in `tests/test_base_rates.py` (27 original + 21 new)
- 30 tests in `tests/test_fair_value.py` (21 original + 9 new)

## Verification

```
# DB columns
['condition_id', 'question', 'final_resolution', 'last_traded_price', 'category',
 'end_date', 'collected_at', 'clob_token_id', 'price_at_7d', 'price_at_14d',
 'price_at_30d', 'price_at_60d']

# Confidence note with horizon=14
"Base rate from 47 historical markets in 60-70% bucket at 14 days before resolution (yes_rate=61.3%)."
```

## Deviations from Plan

### Auto-added: `clob_token_id` column (Rule 2 — Missing critical functionality)

- **Found during:** Task 1 research
- **Issue:** CLOB `/prices-history` requires a token ID, not condition_id. Without storing the token ID at collection time, backfill is impossible without re-fetching all Gamma data.
- **Fix:** Added `clob_token_id TEXT` column and `_extract_yes_token_id()` function; stored during `collect_resolved_markets()`.
- **Files modified:** `scout/base_rates.py`

### Auto-changed: `_make_in_memory_db()` test helper (Rule 3 — Blocking issue)

- **Found during:** Task 1 test writing
- **Issue:** Old helper created a hardcoded schema without new columns; would fail INSERT tests that use new columns.
- **Fix:** Updated helper to use `_get_db(":memory:")` directly; added `_make_legacy_in_memory_db()` for migration tests that explicitly need old schema.
- **Files modified:** `tests/test_base_rates.py`

### Research finding: `polymarket-apis` SDK not used directly

- The `polymarket-apis` package exists and has a `PolymarketClobClient.get_history()` method, but it requires a private key + wallet address for instantiation. Since `/prices-history` is publicly accessible, we call it via httpx directly. This avoids an unnecessary dependency on Web3/wallet infrastructure.

## Commits

| Task | Commit | Description |
|------|--------|-------------|
| Task 1 | `30dd7cd` | feat(15-01): add multi-horizon DB schema and collection |
| Task 2 | `0ba6c53` | feat(15-01): multi-horizon calibration functions and fair_value integration |

## Self-Check

Files verified:
- `C:/dev/github/personal/polymarket_scout/scout/base_rates.py` — FOUND
- `C:/dev/github/personal/polymarket_scout/scout/fair_value.py` — FOUND
- `C:/dev/github/personal/polymarket_scout/tests/test_base_rates.py` — FOUND
- `C:/dev/github/personal/polymarket_scout/tests/test_fair_value.py` — FOUND
