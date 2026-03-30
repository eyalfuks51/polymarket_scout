---
phase: 08-fix-calibration-scale
verified: 2026-03-29T00:00:00Z
status: passed
score: 3/3 must-haves verified
gaps: []
human_verification:
  - test: "Open dashboard in browser, navigate to the performance/calibration section"
    expected: "Scatter dots render within the visible [0,1] chart area on both axes; perfect-calibration reference diagonal is visible; tooltip shows percentage values correctly"
    why_human: "Visual chart rendering and dot placement cannot be verified programmatically — requires a live browser with resolved calibration data"
---

# Phase 08: Fix Calibration Scale Verification Report

**Phase Goal:** Normalize calibration data so the dashboard chart renders AI-predicted vs actual probability correctly — closing the last blocker gap from the v1.0 milestone audit.
**Verified:** 2026-03-29
**Status:** passed
**Re-verification:** No — initial verification

---

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | GET /api/performance returns avg_predicted values in 0-1 range (not 0-100) | VERIFIED | `calibration.py:121` divides by `/ 100.0`; routes.py passes through verbatim; all 16 pytest tests pass |
| 2 | CalibrationChart scatter dots render within visible [0,1] domain on both axes | VERIFIED (automated) / HUMAN for visual | `CalibrationChart.tsx:44,52` — XAxis and YAxis both declare `domain={[0, 1]}`; upstream data now matches this domain |
| 3 | calibration_error is computed correctly as avg_predicted minus avg_actual (both 0-1 scale) | VERIFIED | `calibration.py:123` — `calibration_error = avg_predicted - avg_actual`; no double-division; test at line 311 confirms formula |

**Score:** 3/3 truths verified

---

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `scout/trading/calibration.py` | Normalized avg_predicted in compute_buckets() with `/ 100.0` | VERIFIED | Line 121: `avg_predicted = sum(r.ai_probability for r in rows) / len(rows) / 100.0` |
| `tests/test_calibration.py` | Updated assertions for 0-1 scale avg_predicted (contains `0.65`) | VERIFIED | Lines 190, 253: `abs(b.avg_predicted - 0.65) < 1e-6`; line 311: `expected_error = 0.70 - 0.6` |

---

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `scout/trading/calibration.py` | `scout/api/routes.py` | CalibrationBucketOut pass-through of avg_predicted | WIRED | `routes.py:429` — `avg_predicted=b.avg_predicted` passes the now-normalized 0-1 value verbatim into the Pydantic response model |
| `scout/api/routes.py` | `dashboard/src/components/CalibrationChart.tsx` | GET /api/performance JSON response | WIRED | `CalibrationChart.tsx:44,52` — both XAxis and YAxis declare `domain={[0, 1]}`; data is consumed via `performance?.calibration_buckets` and passed directly to `<Scatter data={calibrationBuckets} />` |

---

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|-------------|-------------|--------|----------|
| CAL-03 | 08-01-PLAN.md | Dashboard displays calibration chart showing AI accuracy by probability bucket | SATISFIED | `CalibrationChart.tsx` fetches from `/api/performance`, renders `calibration_buckets` as a ScatterChart; data is now correctly normalized so bucket dots land in the chart domain |
| DASH-06 | 08-01-PLAN.md | Dashboard displays AI calibration chart (predicted vs actual probability) | SATISFIED | `CalibrationChart.tsx` renders a ScatterChart with XAxis=avg_predicted, YAxis=avg_actual, both domain [0,1], plus a perfect-calibration reference diagonal |

Both CAL-03 and DASH-06 are confirmed mapped to Phase 8 in REQUIREMENTS.md traceability table (lines 146, 160). No orphaned requirements.

---

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| — | — | None found | — | — |

No TODO/FIXME/HACK/placeholder comments. No empty implementations. No double-division. No stub returns. `/ 100.0` appears exactly once in `compute_buckets()`, on the `avg_predicted` line only — not on `calibration_error`.

---

### Human Verification Required

#### 1. CalibrationChart visual rendering

**Test:** Run the dashboard with at least 5 resolved calibration log entries and navigate to the performance section containing the calibration chart.
**Expected:** Scatter dots appear within the visible square plot area (x and y both between 0 and 1); the dashed reference diagonal runs corner-to-corner; the tooltip formatter displays percentages (e.g., "65.0%" not "0.65").
**Why human:** Recharts domain clamping and pixel placement cannot be verified by static analysis. The formatter function at `CalibrationChart.tsx:63-66` multiplies value by 100 for display — this is correct only if incoming data is 0-1, which is now the case, but confirming the tooltip renders as "65.0%" rather than "0.065%" requires a browser run.

---

### Gaps Summary

No gaps. The fix is minimal, surgical, and fully verified:

- Root cause (raw 0-100 `ai_probability` summed without normalization) is eliminated at the single correct layer (`compute_buckets()`).
- The `/ 100.0` normalization appears exactly once and in the right place.
- `calibration_error` is the simple subtraction `avg_predicted - avg_actual` with no vestigial `/100.0`.
- All 16 calibration tests pass, including the 3 updated assertions that now assert 0-1 scale values.
- The routes.py pass-through is unchanged and correct — it forwards whatever `compute_buckets()` returns.
- `CalibrationChart.tsx` is unchanged and was already correct — `domain={[0, 1]}` on both axes matches the now-normalized data.
- Commit `535314b` is present in git history and matches the SUMMARY documentation.
- Both requirement IDs (CAL-03, DASH-06) are correctly mapped to Phase 8 in REQUIREMENTS.md and are satisfied by the implementation.

The only remaining item is a visual browser check to confirm scatter dot placement and tooltip formatting, which cannot be automated.

---

_Verified: 2026-03-29_
_Verifier: Claude (gsd-verifier)_
