---
phase: quick-5
plan: 01
subsystem: filters, pipeline
tags: [filter, time-horizon, category, scan, pipeline]
dependency_graph:
  requires: [scout/filters.py, scout/pipeline.py, tests/test_filters.py]
  provides: [relaxed time_horizon filter (7-365 days), category passthrough in scan]
  affects: [scan_markets, structural filter pipeline]
tech_stack:
  added: []
  patterns: [category passthrough from events endpoint before structural filters]
key_files:
  modified:
    - scout/filters.py
    - scout/pipeline.py
    - tests/test_filters.py
decisions:
  - max_days_to_resolution changed from 90 to 365 to unblock politics markets (6-18 month horizons)
  - Category passthrough from events endpoint preserves category before fetch_market_data re-fetch loses it via /markets
  - Diagnostic logging added for category=None markets at scan start and after passthrough
metrics:
  duration: ~8 min
  completed: "2026-04-02"
  tasks_completed: 2
  files_modified: 3
---

# Phase quick-5 Plan 01: Relax Time Horizon + Category Passthrough Summary

**One-liner:** Relaxed max_days_to_resolution from 90 to 365 and fixed category loss in scan_markets by passing category from events endpoint through to fetch_market_data result.

## What Was Done

### Task 1: Relax time_horizon max to 365 days and fix category passthrough

**Fix 1 — Time horizon (scout/filters.py):**
- Changed `max_days_to_resolution: int = 90` to `max_days_to_resolution: int = 365` in FilterConfig.
- Updated module docstring from "Resolution window: 7-90 days" to "Resolution window: 7-365 days".

**Fix 2 — Category passthrough (scout/pipeline.py):**
- In `scan_markets` loop, after `market = await fetch_market_data(condition_id)`, added:
  ```python
  if market.category is None and gm.category is not None:
      market.category = gm.category
  ```
- Added warning log for markets still `category=None` after passthrough.
- Added diagnostic log before main loop: how many markets have `category=None` from events endpoint (found: 32/7297 = 0.4%).

**Test updates (tests/test_filters.py):**
- Updated `test_max_days_default`: asserts 365 (was 90).
- Renamed `test_resolving_in_120_days_rejected` → `test_resolving_in_400_days_rejected` (120d now passes with new 365 max, so test updated to use 400 days).
- Updated `test_rejection_reason_includes_max_context`: asserts "365" in reason (was "90"), uses 400 days.

### Task 2: Scan verification (no code changes)

Ran a structural-filter-only check against live Polymarket data:

**Results:**
- `FilterConfig.max_days_to_resolution = 365` confirmed in runtime config.
- 7,297 markets fetched from events endpoint.
- Only 32 markets (0.4%) have `category=None` from events endpoint — minimal source of false rejections.
- Category passthrough working: 0 category rejections in politics sample.

**Sample passing markets (previously rejected at 90 days):**
- `[world] 273d 0.17 - Will any country leave NATO by December 31, 2026?`
- `[geopolitics] 362d 0.18 - Will Russia capture Sumy by March 31, 2027?`

**Category distribution from events endpoint (top 5):**
- politics: 976, sports: 970, nhl: 784, nba: 736, elections: 563

## Decisions Made

1. **max_days_to_resolution = 365**: Politics markets resolve 6-18 months out — the old 90-day max was systematically blocking the entire target market universe. 365 days covers all realistic political event horizons.

2. **Category passthrough pattern**: `fetch_market_data()` re-fetches via `/markets` endpoint which never returns tag data (confirmed by quick-4 decision). The fix is minimal: preserve `gm.category` from the events endpoint when `market.category is None` after re-fetch.

3. **Diagnostic logging retained**: The category=None diagnostic at scan start (pre-loop) and post-passthrough warning give ongoing observability into data quality from the events endpoint.

## Commits

| Task | Commit | Description |
|------|--------|-------------|
| 1    | b68d7ce | fix(quick-5-01): relax time_horizon max to 365 days and fix category passthrough |
| 2    | (no code change — verification only) | |

## Test Results

```
47 passed in 1.11s
```

All 47 filter tests pass.

## Deviations from Plan

None - plan executed exactly as written.

## Self-Check: PASSED

- scout/filters.py: FOUND, max_days_to_resolution=365
- scout/pipeline.py: FOUND, category passthrough in scan_markets loop
- tests/test_filters.py: FOUND, test_max_days_default asserts 365
- Commit b68d7ce: FOUND
