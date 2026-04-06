---
phase: 25-category-calibration
plan: 02
subsystem: calibration
tags: [sqlite, click, rich, base-rates, fair-value, pipeline, category-filtering]

# Dependency graph
requires:
  - phase: 25-category-calibration-P01
    provides: category param in compute_base_rate_table, get_base_rate, compute_fair_value; _MIN_CATEGORY_BUCKET_SAMPLE constant

provides:
  - "--category flag on `scout base-rates show` CLI with fallback column and graceful unknown-slug handling"
  - "market.category wired into compute_fair_value in both analyze_market and scan_markets deep-analysis loop"

affects: [pipeline, fair_value, base_rates, cli]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Category-filtered CLI tables with Fallback column (global_buckets param to _show_horizon_table)"
    - "Graceful unknown-category: print warning, show global table, exit 0"

key-files:
  created: []
  modified:
    - scout/base_rates.py
    - scout/pipeline.py
    - tests/test_base_rates.py
    - tests/test_pipeline_v2.py

key-decisions:
  - "global_buckets optional param on _show_horizon_table renders Fallback column only when category mode is active — no-category path is zero-change"
  - "Unknown category slug: print yellow warning, display global fallback table, return early — no crash, no empty output"

patterns-established:
  - "Category-mode CLI display: compute category buckets + global buckets in parallel, pass both to _show_horizon_table for Fallback column"

requirements-completed: [CALS-04, CALS-03]

# Metrics
duration: 15min
completed: 2026-04-06
---

# Phase 25 Plan 02: Category Calibration CLI + Pipeline Wiring Summary

**Category-aware `scout base-rates show --category` CLI with Fallback column, plus market.category threaded into both compute_fair_value call sites in pipeline.py**

## Performance

- **Duration:** ~15 min
- **Started:** 2026-04-06T16:15:00Z
- **Completed:** 2026-04-06T16:30:00Z
- **Tasks:** 2
- **Files modified:** 4

## Accomplishments
- Extended `_show_horizon_table` with optional `global_buckets` parameter that adds a "Fallback" column marking low-sample buckets as "[dim]global[/dim]"
- Added `--category` Click option to `show_cmd` with graceful unknown-slug handling (yellow warning + global fallback table, exit 0)
- Added `category=market.category` to `compute_fair_value` call in `analyze_market` Stage 5
- Added `category=report.market_data.category` to `compute_fair_value` call in `scan_markets` deep-analysis loop
- Added `TestShowCmd` (3 tests) and `TestCategoryCalibrationWiring` (1 test) — all 82 tests in the two key files pass

## Task Commits

Each task was committed atomically:

1. **Task 1: Add --category option to base-rates show CLI command** - `35be702` (feat)
2. **Task 2: Wire category into pipeline compute_fair_value calls** - `0d6e5aa` (feat)

**Plan metadata:** (final commit below)

## Files Created/Modified
- `scout/base_rates.py` - Extended `_show_horizon_table` with `global_buckets` param + `--category` option in `show_cmd`
- `scout/pipeline.py` - Added `category=market.category` and `category=report.market_data.category` to two `compute_fair_value` call sites
- `tests/test_base_rates.py` - Added `TestShowCmd` class with 3 tests; imported `show_cmd`, `CliRunner`, `_MIN_CATEGORY_BUCKET_SAMPLE`
- `tests/test_pipeline_v2.py` - Added `TestCategoryCalibrationWiring.test_analyze_market_passes_category_to_fair_value`

## Decisions Made
- `global_buckets` optional param on `_show_horizon_table` renders Fallback column only when category mode is active — no-category path is zero-change (backwards compatible)
- Unknown category slug: print yellow warning, display global fallback table, return early — no crash, no empty output per CALS-04 spec

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

- Pre-existing test failures in `tests/test_context_engine.py` (17 failures) and `tests/test_db.py` (1 failure) are unrelated to this plan and were present before changes — confirmed by running the suite on committed code before changes.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Phase 25 plans 01 and 02 are complete — category-aware calibration is fully wired end-to-end
- `scout analyze <url>` now uses category-specific base rates automatically
- `scout base-rates show --category <slug>` provides per-category calibration inspection

## Self-Check: PASSED

- scout/base_rates.py: FOUND
- scout/pipeline.py: FOUND
- tests/test_base_rates.py: FOUND
- tests/test_pipeline_v2.py: FOUND
- 25-02-SUMMARY.md: FOUND
- Commit 35be702: FOUND
- Commit 0d6e5aa: FOUND

---
*Phase: 25-category-calibration*
*Completed: 2026-04-06*
