---
phase: 08-fix-calibration-scale
plan: "01"
subsystem: api
tags: [calibration, python, pytest, recharts]

requires:
  - phase: 07-react-dashboard
    provides: CalibrationChart with domain=[0,1] axes expecting 0-1 scale avg_predicted

provides:
  - avg_predicted normalized to 0-1 in CalibrationBucket.compute_buckets()
  - calibration_error simplified to avg_predicted - avg_actual (no double-division)
  - Updated docstring and test assertions confirming 0-1 scale

affects:
  - scout/api/routes.py (pass-through, CalibrationBucketOut unchanged but now receives correct values)
  - dashboard/src/components/CalibrationChart.tsx (scatter dots now within visible [0,1] domain)

tech-stack:
  added: []
  patterns:
    - "Normalize raw DB values (ai_probability 0-100) at aggregation layer, not at display/API layer"

key-files:
  created: []
  modified:
    - scout/trading/calibration.py
    - tests/test_calibration.py

key-decisions:
  - "Divide avg_predicted by 100.0 at compute time so all downstream consumers receive 0-1 values without extra transforms"

patterns-established:
  - "Single normalization point: divide by 100.0 in compute_buckets(), not in routes or frontend"

requirements-completed:
  - CAL-03
  - DASH-06

duration: 5min
completed: 2026-03-29
---

# Phase 08 Plan 01: Fix Calibration Scale Summary

**avg_predicted normalized from 0-100 to 0-1 in CalibrationTracker.compute_buckets(), fixing off-screen scatter dots in CalibrationChart**

## Performance

- **Duration:** 5 min
- **Started:** 2026-03-29T14:00:00Z
- **Completed:** 2026-03-29T14:05:00Z
- **Tasks:** 1
- **Files modified:** 2

## Accomplishments

- Fixed root cause: `avg_predicted` was stored/summed as raw 0-100 percentage but chart axis domain was [0,1], placing all scatter dots 65x off-screen
- Added `/ 100.0` division at `compute_buckets()` calculation time so CalibrationBucket always emits 0-1 values
- Simplified `calibration_error` from `(avg_predicted / 100.0) - avg_actual` to `avg_predicted - avg_actual` (no double-division)
- Updated CalibrationBucket docstring to reflect 0-1 scale contract
- Updated 3 test assertions (65.0 -> 0.65; `(70.0/100.0)-0.6` -> `0.70-0.6`)
- All 16 tests pass

## Task Commits

Each task was committed atomically:

1. **Task 1: Normalize avg_predicted and update calibration_error formula** - `535314b` (fix)

**Plan metadata:** (pending docs commit)

## Files Created/Modified

- `scout/trading/calibration.py` - Added `/ 100.0` to avg_predicted; simplified calibration_error; updated docstring
- `tests/test_calibration.py` - Updated 3 assertions to use 0-1 scale values

## Decisions Made

- Single normalization point at `compute_buckets()` keeps all downstream code (routes.py, CalibrationChart.tsx) unchanged — the fix is at the correct layer.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None - changes were mechanical and all 16 tests passed on first run.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- CalibrationChart scatter dots will now render within the visible [0,1] domain on both axes
- No changes needed to routes.py, models.py, executor.py, or CalibrationChart.tsx
- v1.0 calibration gap closed

## Self-Check: PASSED

- FOUND: scout/trading/calibration.py
- FOUND: tests/test_calibration.py
- FOUND: .planning/phases/08-fix-calibration-scale/08-01-SUMMARY.md
- FOUND: commit 535314b (fix(08-01): normalize avg_predicted to 0-1 scale in compute_buckets())

---
*Phase: 08-fix-calibration-scale*
*Completed: 2026-03-29*
