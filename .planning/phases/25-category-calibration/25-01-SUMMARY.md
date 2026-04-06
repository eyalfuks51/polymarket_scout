---
phase: 25-category-calibration
plan: "01"
subsystem: base-rates
tags: [calibration, category-filter, fallback, base-rates, fair-value]
dependency_graph:
  requires: []
  provides: [compute_base_rate_table(category), get_base_rate(category), compute_fair_value(category)]
  affects: [scout/base_rates.py, scout/fair_value.py]
tech_stack:
  added: []
  patterns: [optional-param-backward-compat, category-filtered-sql-query, tiered-fallback-with-source-tag]
key_files:
  created: []
  modified:
    - scout/base_rates.py
    - scout/fair_value.py
    - tests/test_base_rates.py
    - tests/test_fair_value.py
decisions:
  - "_MIN_CATEGORY_BUCKET_SAMPLE=20 constant added in base_rates.py; distinct from _MIN_BUCKET_SAMPLE=10 to enforce higher confidence bar for per-category filtering"
  - "get_base_rate with category param makes two compute_base_rate_table calls (category-filtered first, global second) to avoid passing conn twice through complex fallback chains"
  - "confidence_note for global_fallback explicitly names the category and bucket to aid debugging"
metrics:
  duration_minutes: 25
  completed_date: "2026-04-06"
  tasks_completed: 2
  files_modified: 4
requirements_satisfied: [CALS-01, CALS-02, CALS-03]
---

# Phase 25 Plan 01: Category-Calibrated Base Rates Summary

**One-liner:** Category-filtered base rate table with 20-sample threshold and automatic global-bucket fallback (source='global_fallback') threaded through compute_fair_value.

## Tasks Completed

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 1 | Add category param to compute_base_rate_table and get_base_rate | 6fb3755 | scout/base_rates.py, tests/test_base_rates.py |
| 2 | Add category param to compute_fair_value and update confidence_note | 2285564 | scout/fair_value.py, tests/test_fair_value.py |

## What Was Built

### Task 1: base_rates.py

**New constant:**
```python
_MIN_CATEGORY_BUCKET_SAMPLE = 20  # fallback threshold for per-category buckets (CALS-02)
```

**compute_base_rate_table** extended with `category: str | None = None`. When category is not None, appends `WHERE category = ?` (or `AND category = ?` after existing horizon NULL filter) using parameterized queries. When category=None, identical to pre-phase behavior.

**get_base_rate** extended with `category: str | None = None`. When category is provided:
1. Calls compute_base_rate_table(category=category) — category-filtered table
2. If bucket count >= 20: returns (rate, count, "bucket")
3. Calls compute_base_rate_table(category=None) — global table
4. If global bucket count >= 10: returns (rate, count, "global_fallback")
5. Falls through to existing subcategory/category fallback (unchanged)

When category=None: existing behavior unchanged, no second table call.

### Task 2: fair_value.py

**compute_fair_value** extended with `category: str | None = None` param. Threaded to get_base_rate call.

**New confidence_note branch** for `source == "global_fallback"`:
```
Global fallback: category '{category}' has fewer than 20 samples in {bucket}% bucket.
Using global bucket rate from {N} markets (yes_rate=X%).
```

Import of `_MIN_CATEGORY_BUCKET_SAMPLE` from base_rates for use in the note.

## Tests Added

**TestCategoryFilteredTable** (3 tests):
- test_category_filter_isolates_rows: 25 electoral-politics + 10 sports; category filter returns only 25
- test_category_none_returns_all_rows: Same DB; category=None returns all 35
- test_unknown_category_returns_zero_counts: 8 buckets all count=0

**TestGetBaseRateCategoryParam** (3 tests):
- test_category_bucket_sufficient_uses_category_rate: 25 rows >= 20 threshold -> source='bucket'
- test_category_bucket_insufficient_falls_back_to_global: 5 category + 15 global -> source='global_fallback'
- test_category_none_unchanged: category=None identical to no-category call

**TestComputeFairValueCategory** (3 tests):
- test_category_param_uses_category_rate: category kwarg passed to get_base_rate
- test_global_fallback_source_produces_correct_note: note contains "global fallback" and count
- test_category_none_unchanged: category=None passes None to get_base_rate

**Total:** 68 base_rates tests + 33 fair_value tests = 101 passing

## Verification Results

```
tests/test_base_rates.py: 68 passed
tests/test_fair_value.py: 33 passed
```

Pre-existing failures (out of scope, not regression):
- tests/test_rules.py — pre-existing, documented in STATE.md blockers
- tests/test_pipeline.py — pre-existing pytest collection crash (I/O on closed file, asyncio/pytest version conflict)
- tests/test_bridge.py — pre-existing collection crash (same issue)
- tests/test_api.py — 1 pre-existing failure unrelated to base_rates/fair_value
- tests/test_db.py — 1 pre-existing failure unrelated to base_rates/fair_value

## Deviations from Plan

**1. [Rule 1 - Bug] Renamed TestGetBaseRateCategoryFallback to TestGetBaseRateCategoryParam**
- **Found during:** Task 1 test authoring
- **Issue:** A pre-existing TestGetBaseRateCategoryFallback class existed in the file for testing the old subcategory/category fallback logic. Python silently ran only the second class with the same name, hiding my new tests.
- **Fix:** Renamed my new class to TestGetBaseRateCategoryParam to avoid shadowing.
- **Files modified:** tests/test_base_rates.py
- **Commit:** included in 6fb3755

Otherwise the plan executed exactly as written.

## Key Decisions

1. `_MIN_CATEGORY_BUCKET_SAMPLE=20` is a distinct constant from `_MIN_BUCKET_SAMPLE=10` — the higher bar is intentional: per-category data is sparser, so a larger minimum is required before trusting it over the global rate.
2. `get_base_rate` with category param makes two `compute_base_rate_table` calls rather than one — this is intentional. The alternative (returning both tables in one call) would have changed the existing no-category path signature and required larger refactoring.
3. All new params use `None` defaults — full backwards compatibility, zero impact on callers not passing category.

## Self-Check: PASSED

- scout/base_rates.py: FOUND
- scout/fair_value.py: FOUND
- tests/test_base_rates.py: FOUND
- tests/test_fair_value.py: FOUND
- Commit 6fb3755: FOUND
- Commit 2285564: FOUND
- 101 tests pass (test_base_rates.py + test_fair_value.py)
