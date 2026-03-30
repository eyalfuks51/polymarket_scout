# Phase 8: Fix CalibrationChart Scale Mismatch - Research

**Researched:** 2026-03-29
**Domain:** Python data normalization, FastAPI response serialization, Recharts ScatterChart
**Confidence:** HIGH

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| CAL-03 | Dashboard displays calibration chart showing AI accuracy by probability bucket | Chart already exists (CalibrationChart.tsx); fix is API data normalization so scatter dots land in [0,1] domain |
| DASH-06 | Dashboard displays AI calibration chart (predicted vs actual probability) | CalibrationChart renders with XAxis/YAxis domain=[0,1]; scatter dots fall outside domain because avg_predicted arrives in [0,100] range |
</phase_requirements>

---

## Summary

The calibration chart already exists and is wired up correctly end-to-end: `CalibrationChart.tsx` fetches `GET /api/performance`, extracts `calibration_buckets`, and plots each bucket as a scatter point with `avg_predicted` on the X-axis and `avg_actual` on the Y-axis. Both axes declare `domain={[0, 1]}`.

The bug is a single-layer normalization gap in `CalibrationTracker.compute_buckets()` (line 121 of `scout/trading/calibration.py`). The method returns `avg_predicted` as the raw mean of `ai_probability` DB values, which are stored on the **0-100 scale** (confirmed: Claude returns 0-100, executor stores it directly, no normalization applied). So `avg_predicted` arrives at the chart as e.g. `65.0` while the axis domain is `[0, 1]` — the dots render 65x too far to the right and are invisible.

The fix is one line in `compute_buckets()`: divide `avg_predicted` by `100.0` before populating the `CalibrationBucket` dataclass. The `calibration_error` formula already normalizes (`avg_predicted / 100.0 - avg_actual`) which proves the intent was always 0-1; it just wasn't applied to the returned `avg_predicted` field itself.

**Primary recommendation:** In `scout/trading/calibration.py::compute_buckets`, change `avg_predicted = sum(r.ai_probability for r in rows) / len(rows)` to `avg_predicted = sum(r.ai_probability for r in rows) / len(rows) / 100.0`. Then update the existing `test_calibration.py` assertions to expect 0-1 values, and verify the API test confirms the contract. No frontend changes needed.

---

## Bug Analysis (HIGH confidence)

### The Scale Chain

| Layer | Field | Scale | Source |
|-------|-------|-------|--------|
| Claude API response | `probability` | 0-100 integer | AI-02 requirement + claude_runner.py |
| `CalibrationLogRow.ai_probability` (DB) | raw value stored by executor | 0-100 | executor.py line 127: `ai_probability=ai_probability` (no transform) |
| `compute_buckets()` → `avg_predicted` | arithmetic mean of DB values | **0-100** (bug) | calibration.py line 121 |
| `CalibrationBucketOut.avg_predicted` | passed through unchanged | **0-100** (bug) | routes.py lines 427-430 |
| `CalibrationChart.tsx` XAxis | expects | 0-1 | domain={[0, 1]} |

### Evidence the Intent was 0-1

`calibration_error` is computed as:
```python
calibration_error = (avg_predicted / 100.0) - avg_actual
```
This line divides by 100 proving the domain was meant to be 0-1. The author normalized for `calibration_error` but forgot to normalize `avg_predicted` itself before returning it in the bucket.

### avg_actual is Already Correct

`avg_actual` is the mean of `actual_outcome` values. `actual_outcome` is populated by `fill_outcome()` as `1.0` (YES) or `0.0` (NO) — it is already in the 0-1 range. No fix needed there.

### No DB Schema Change Needed

`ai_probability` in the DB stays as-is (0-100 scale). The fix is purely in `compute_buckets()` at the point of aggregation. This is the correct layer because:
1. The DB stores raw AI output — changing the scale there would break all other callers (rules engine, kelly formula, recommendation row)
2. The bucket is an aggregated view concern; it should present data in the chart's native units

---

## Standard Stack

### Core (all already installed)
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| FastAPI + Pydantic | already pinned | API response model `CalibrationBucketOut` | Validates float fields; no change needed |
| SQLAlchemy | already pinned | ORM query in `compute_buckets()` | ORM layer is correct |
| Recharts | already installed | `ScatterChart` in CalibrationChart | `domain={[0,1]}` already set |
| pytest | already installed | Test coverage of calibration logic | `test_calibration.py` exists |

No new packages required.

---

## Architecture Patterns

### Where the Fix Lives

```
scout/
└── trading/
    └── calibration.py    # SINGLE file to modify — compute_buckets() method
tests/
└── test_calibration.py   # Update assertions for 0-1 expected values
```

The fix does NOT touch:
- `scout/api/routes.py` — passes `b.avg_predicted` through verbatim; correct after fix
- `scout/db/models.py` — DB column stays 0-100
- `scout/trading/executor.py` — stores 0-100; correct and intentional
- `dashboard/src/components/CalibrationChart.tsx` — already correct, domain=[0,1]
- `dashboard/src/types/api.ts` — type is `number`, unchanged

### Pattern: Normalize at Aggregation Boundary (HIGH confidence)

**What:** When data is stored in one scale (0-100) for one set of consumers (rules engine, Kelly formula), normalize to the chart's scale (0-1) at the aggregation/API boundary, not in storage.

**Example after fix:**
```python
# scout/trading/calibration.py — compute_buckets(), inside for loop
avg_predicted = sum(r.ai_probability for r in rows) / len(rows) / 100.0  # normalize to 0-1
avg_actual = sum(r.actual_outcome for r in rows) / len(rows)             # already 0-1
calibration_error = avg_predicted - avg_actual                           # both now same scale
```

Note: `calibration_error` formula also simplifies — the `/100.0` moves up to `avg_predicted`, so `calibration_error` no longer needs its own division.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Normalization | Custom middleware or frontend transform | One division in compute_buckets() | All callers get correct data; frontend stays clean |
| Chart axis rescaling | Recharts `tickFormatter` workaround | Fix the data at source | Frontend rescaling masks the bug instead of fixing it |

---

## Common Pitfalls

### Pitfall 1: Fixing in the Wrong Layer
**What goes wrong:** Adding `/ 100.0` in `routes.py` or in `CalibrationChart.tsx` instead of `calibration.py`
**Why it happens:** Routes.py is close to the API boundary; chart component is where the symptom appears
**How to avoid:** Fix at the computation source (`compute_buckets`). Routes.py is a thin pass-through. Frontend fixes hide data contract bugs.

### Pitfall 2: Double-Normalizing calibration_error
**What goes wrong:** After moving the `/100.0` to `avg_predicted`, forgetting to remove the `/100.0` from the `calibration_error` formula
**Before fix:** `calibration_error = (avg_predicted / 100.0) - avg_actual` (where `avg_predicted` was 0-100)
**After fix:** `calibration_error = avg_predicted - avg_actual` (where `avg_predicted` is now 0-1)
**Warning sign:** `calibration_error` values suddenly appear 100x smaller than expected

### Pitfall 3: Stale Test Assertions
**What goes wrong:** Tests in `test_calibration.py` assert `avg_predicted == 65.0` for an input of 65.0 — these tests will fail after the fix
**How to avoid:** Update every `avg_predicted` assertion to the 0-1 equivalent (e.g. `65.0` → `0.65`). Same for `calibration_error` formula validations that reference the old un-normalized `avg_predicted`.

---

## Code Examples

### The Fix (verified against existing code)

```python
# scout/trading/calibration.py — compute_buckets(), inside the for-loop
# BEFORE (bug):
avg_predicted = sum(r.ai_probability for r in rows) / len(rows)          # 0-100
calibration_error = (avg_predicted / 100.0) - avg_actual

# AFTER (fix):
avg_predicted = sum(r.ai_probability for r in rows) / len(rows) / 100.0  # 0-1
calibration_error = avg_predicted - avg_actual                            # both 0-1
```

### Existing Test Pattern to Update

```python
# tests/test_calibration.py — test_compute_buckets_single_bucket
# BEFORE:
assert abs(b.avg_predicted - 65.0) < 1e-6
# calibration_error = 65/100 - 1.0 = -0.35
assert abs(b.calibration_error - (0.65 - 1.0)) < 1e-6

# AFTER:
assert abs(b.avg_predicted - 0.65) < 1e-6
# calibration_error = 0.65 - 1.0 = -0.35  (unchanged magnitude)
assert abs(b.calibration_error - (0.65 - 1.0)) < 1e-6  # same assertion still holds
```

### Affected Test Assertions (complete list)

All `test_calibration.py` tests that reference `b.avg_predicted` or `b.calibration_error`:

| Test | Current assertion | After fix |
|------|------------------|-----------|
| `test_compute_buckets_single_bucket` | `avg_predicted == 65.0` | `avg_predicted == 0.65` |
| `test_compute_buckets_averages_within_bucket` | `avg_predicted == 65.0` (=(61+69)/2) | `avg_predicted == 0.65` |
| `test_compute_buckets_calibration_error_formula` | `expected_error = (70.0 / 100.0) - 0.6` | `expected_error = 0.70 - 0.6` (i.e. `0.10`) |

`calibration_error` magnitude is unchanged — only the formula's structure changes (the `/100.0` is already absorbed into `avg_predicted`).

---

## State of the Art

| Old Approach | Current Approach | Notes |
|--------------|------------------|-------|
| Inline `/ 100.0` in error formula | Normalize `avg_predicted` at computation | Both are correct patterns; normalizing at assignment is cleaner |

---

## Open Questions

1. **Should `CalibrationBucket.avg_predicted` docstring be updated?**
   - What we know: Docstring says "Mean AI probability (0-100 scale)"
   - After fix: Value will be 0-1 scale
   - Recommendation: Yes — update docstring to say "0-1 scale" to prevent future confusion.

2. **Should `test_api.py` have a calibration bucket assertion?**
   - What we know: `test_api.py` exercises `GET /performance` but may not assert on `avg_predicted` range
   - Recommendation: Add or verify one assertion that `avg_predicted` is between 0 and 1 in the API response to lock the contract at the HTTP boundary.

---

## Sources

### Primary (HIGH confidence)
- Direct code inspection: `scout/trading/calibration.py` — confirmed `avg_predicted` is raw 0-100 mean
- Direct code inspection: `scout/trading/executor.py` — confirmed `ai_probability` stored without normalization
- Direct code inspection: `dashboard/src/components/CalibrationChart.tsx` — confirmed `domain={[0,1]}` on both axes
- Direct code inspection: `tests/test_calibration.py` — confirmed assertion values use 0-100 scale (e.g. `65.0`)
- Direct code inspection: `scout/api/routes.py` — confirmed routes pass `b.avg_predicted` through verbatim (no transform layer)

### Secondary (MEDIUM confidence)
- REQUIREMENTS.md: AI-02 documents "Claude returns probability estimate (0-100)" — confirms DB scale is correct
- STATE.md decisions: "Recharts v3 Tooltip formatter requires ValueType|undefined union guard" — confirms Recharts v3 in use, `domain` prop behaviour unchanged

---

## Metadata

**Confidence breakdown:**
- Bug root cause: HIGH — code trace is complete, no ambiguity
- Fix location: HIGH — single line in compute_buckets()
- Test update scope: HIGH — all affected assertions identified from test file review
- Chart rendering: HIGH — domain={[0,1]} verified in component source

**Research date:** 2026-03-29
**Valid until:** Stable — this is a pure logic fix with no external dependencies
