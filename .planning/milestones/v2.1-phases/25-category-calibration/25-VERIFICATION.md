---
phase: 25-category-calibration
verified: 2026-04-06T17:00:00Z
status: passed
score: 7/7 must-haves verified
re_verification: false
---

# Phase 25: Category Calibration Verification Report

**Phase Goal:** Users can compute and inspect base rates filtered to a specific Polymarket category, with automatic fallback to global rates when a bucket lacks sufficient samples
**Verified:** 2026-04-06T17:00:00Z
**Status:** PASSED
**Re-verification:** No — initial verification

---

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | `compute_base_rate_table(category='electoral-politics')` returns rates computed only from rows WHERE category='electoral-politics' | VERIFIED | `base_rates.py:735-751`: parameterized `WHERE category = ?` clause added; `TestCategoryFilteredTable.test_category_filter_isolates_rows` asserts 25-row isolation |
| 2 | For a bucket where category has < 20 samples, `get_base_rate` returns the global bucket rate (source='global_fallback') | VERIFIED | `base_rates.py:841-859`: two-step fallback: category bucket checked against `_MIN_CATEGORY_BUCKET_SAMPLE=20`, then global bucket returned with source='global_fallback'; `TestGetBaseRateCategoryParam.test_category_bucket_insufficient_falls_back_to_global` covers this |
| 3 | `compute_fair_value` accepts `category` param and threads it to `get_base_rate` | VERIFIED | `fair_value.py:71,96-99`: category param declared and passed as kwarg to `get_base_rate`; `TestComputeFairValueCategory.test_category_param_uses_category_rate` confirms |
| 4 | `confidence_note` contains "global fallback" when source='global_fallback' | VERIFIED | `fair_value.py:119-126`: explicit `elif source == "global_fallback"` branch produces note with "Global fallback: category '...'"; `TestComputeFairValueCategory.test_global_fallback_source_produces_correct_note` covers |
| 5 | `scout base-rates show --category electoral-politics` shows category-filtered table with per-bucket sample counts and fallback indicator | VERIFIED | `base_rates.py:1228-1299`: `--category` Click option added; `_show_horizon_table` extended with `global_buckets` param that renders a "Fallback" column marking low-sample buckets as "[dim]global[/dim]"; `TestShowCmd.test_show_category_filters_table` covers |
| 6 | Passing unrecognized category slug returns graceful message, exits 0, no crash, no empty output | VERIFIED | `base_rates.py:1248-1274`: when all category totals == 0, prints yellow warning and displays global table; `TestShowCmd.test_show_unknown_category_graceful` asserts exit_code==0 and message |
| 7 | `analyze_market` and `scan_markets` both pass `market.category` to `compute_fair_value` | VERIFIED | `pipeline.py:130` and `pipeline.py:423`: both call sites have `category=market.category` and `category=report.market_data.category` respectively; `TestCategoryCalibrationWiring.test_analyze_market_passes_category_to_fair_value` confirms kwarg forwarding |

**Score:** 7/7 truths verified

---

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `scout/base_rates.py` | `compute_base_rate_table` with category param; `get_base_rate` with category param and fallback; `_MIN_CATEGORY_BUCKET_SAMPLE=20`; `show_cmd` with `--category` option; `_show_horizon_table` with `global_buckets` param | VERIFIED | All present. Constant at line 81. `compute_base_rate_table` param at line 700. `get_base_rate` param at line 806. `show_cmd` --category option at line 1228. `_show_horizon_table` global_buckets param at line 1158. |
| `scout/fair_value.py` | `compute_fair_value` with `category` param threaded to `get_base_rate`; `global_fallback` branch in confidence_note; import of `_MIN_CATEGORY_BUCKET_SAMPLE` | VERIFIED | category param at line 71; get_base_rate call with category= at line 98; global_fallback branch at line 119; import at line 23 |
| `scout/pipeline.py` | Both `compute_fair_value` call sites pass `market.category` | VERIFIED | Lines 130 and 423 both have category= kwarg |
| `tests/test_base_rates.py` | `TestCategoryFilteredTable` (3 tests), `TestGetBaseRateCategoryParam` (3 tests), `TestShowCmd` (3 tests) | VERIFIED | All classes present at lines 963, 1018, 1186 |
| `tests/test_fair_value.py` | `TestComputeFairValueCategory` (3 tests) | VERIFIED | Class present at line 309 with all 3 test methods |
| `tests/test_pipeline_v2.py` | `TestCategoryCalibrationWiring` with `test_analyze_market_passes_category_to_fair_value` | VERIFIED | Class at line 451, test method at line 455 |

---

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `fair_value.compute_fair_value` | `base_rates.get_base_rate` | `category=category` kwarg | WIRED | `fair_value.py:96-99`: category passed directly in get_base_rate call |
| `base_rates.get_base_rate` | `base_rates.compute_base_rate_table` | `category=category` kwarg | WIRED | `base_rates.py:843-855`: two compute_base_rate_table calls with category= and category=None |
| `show_cmd --category` | `compute_base_rate_table` | `category=category` kwarg | WIRED | `base_rates.py:1245,1279,1280`: show_cmd passes category to compute_base_rate_table in all branches |
| `pipeline.analyze_market` | `fair_value.compute_fair_value` | `category=market.category` | WIRED | `pipeline.py:130`: explicit category=market.category kwarg |
| `pipeline.scan_markets` | `fair_value.compute_fair_value` | `category=report.market_data.category` | WIRED | `pipeline.py:423`: explicit category= kwarg in deep-analysis loop |

---

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|------------|-------------|--------|----------|
| CALS-01 | 25-01 | `compute_base_rate_table` accepts optional category filter, returning resolution rates computed only from markets in that category | SATISFIED | Parameterized WHERE clause at base_rates.py:735-751; 3 tests in TestCategoryFilteredTable |
| CALS-02 | 25-01 | Category-specific base rate computation falls back to global table when a bucket has fewer than 20 samples | SATISFIED | Two-step fallback in get_base_rate at base_rates.py:841-859; `_MIN_CATEGORY_BUCKET_SAMPLE=20` constant; TestGetBaseRateCategoryParam covers both sufficient and insufficient cases |
| CALS-03 | 25-01, 25-02 | `compute_fair_value` accepts optional category parameter, uses category-specific base rate first with automatic fallback to global | SATISFIED | category param in fair_value.py:71; pipeline.py:130,423 both wire market.category through; TestCategoryCalibrationWiring confirms kwarg |
| CALS-04 | 25-02 | User can run `scout base-rates show --category <slug>` and see category-filtered calibration table with per-bucket sample counts | SATISFIED | --category Click option at base_rates.py:1228; Fallback column in _show_horizon_table; graceful unknown-slug at lines 1248-1274; TestShowCmd (3 tests) |

All 4 requirements accounted for. REQUIREMENTS.md shows all 4 marked complete and mapped to Phase 25.

---

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| `scout/base_rates.py` | 345 | `# placeholder` comment | Info | Pre-existing comment about 0.5 placeholder for zero lastTradePrice from API — not related to this phase, no impact on category calibration |

No blockers or warnings found in phase-modified code.

---

### Human Verification Required

No items require human verification. All success criteria are programmatically verifiable and confirmed by the test suite (115 tests passed: 82 from test_base_rates.py + test_fair_value.py combined, plus test_pipeline_v2.py tests).

---

### Test Run Results

```
tests/test_base_rates.py + tests/test_fair_value.py + tests/test_pipeline_v2.py
115 passed in 32.61s
```

Pre-existing failures (out of scope, not regressions from this phase):
- `tests/test_rules.py` — documented pre-existing blocker in STATE.md
- `tests/test_pipeline.py` — pre-existing pytest collection crash (asyncio/pytest conflict)
- `tests/test_bridge.py` — pre-existing collection crash (same issue)
- `tests/test_context_engine.py` — pre-existing failures unrelated to base_rates/fair_value/pipeline category wiring
- `tests/test_api.py` — 1 pre-existing failure unrelated to this phase

---

### Gaps Summary

No gaps. All 7 observable truths verified, all 4 requirements satisfied, all 5 key links wired, all 6 artifacts substantive and non-stub, 115 tests pass.

---

_Verified: 2026-04-06T17:00:00Z_
_Verifier: Claude (gsd-verifier)_
