---
phase: 26-trade-quality-guards
plan: "01"
subsystem: testing
tags: [filters, spread, clob, paper-trading, tdd]

# Dependency graph
requires:
  - phase: quick-10
    provides: spread filter (was fail-open) and MAX_OPEN_POSITIONS=20 cap
provides:
  - Fail-closed spread filter: spread=None → rejection with human-readable reason
  - Updated test asserting spread=None is rejected (not passed)
  - STATE.md decision updated from quick-10 fail-open to Phase 26 fail-closed
affects:
  - Any caller that previously relied on spread=None markets being allowed through

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Fail-closed guard: missing CLOB data = reject, not pass (no implicit trust of absent data)"
    - "_make_market() test helper default spread=0.03 — helper should default to passing state"

key-files:
  created: []
  modified:
    - scout/filters.py
    - tests/test_filters.py
    - .planning/STATE.md

key-decisions:
  - "spread=None markets FAIL spread filter — fail-closed: no CLOB data means execution cannot be confirmed (reverses quick-10 fail-open behavior)"

patterns-established:
  - "Fail-closed pattern: if data needed for safety check is absent, reject rather than allow through"

requirements-completed:
  - TQG-01
  - TQG-02

# Metrics
duration: 3min
completed: 2026-04-06
---

# Phase 26 Plan 01: Trade Quality Guards Summary

**Spread filter flipped from fail-open to fail-closed: spread=None now rejects with "Spread data unavailable: CLOB call failed", preventing unverifiable markets from entering the paper portfolio**

## Performance

- **Duration:** 3 min
- **Started:** 2026-04-06T20:37:41Z
- **Completed:** 2026-04-06T20:40:05Z
- **Tasks:** 2
- **Files modified:** 3

## Accomplishments

- `scout/filters.py` section 5 rewritten: `if market.spread is None` now appends rejection reason instead of skipping
- `tests/test_filters.py` `test_spread_filter_none` updated to assert `passed=False` with "unavailable" in rejection reasons
- `_make_market()` default spread fixed to `0.03` so all passing-market tests remain valid
- STATE.md decision entry updated: quick-10 fail-open entry replaced with Phase 26 fail-closed decision
- TQG-02 (MAX_OPEN_POSITIONS=20 cap) confirmed complete: 4 tests pass

## Task Commits

1. **Task 1: Flip spread=None from pass to reject in filters.py and update test** - `c8dac23` (feat)
2. **Task 2: Update STATE.md decision entry and verify TQG-02 (position cap)** - `fdc58b7` (chore)

## Files Created/Modified

- `scout/filters.py` - Section 5 spread check: fail-closed guard for spread=None
- `tests/test_filters.py` - Updated test_spread_filter_none + _make_market default spread + ambiguity test fix
- `.planning/STATE.md` - quick-10 spread decision replaced with Phase 26 fail-closed decision

## Decisions Made

- **Fail-closed for spread=None:** No CLOB data means we cannot confirm realistic execution conditions. A market that can't be verified should not enter the paper portfolio. This reverses the quick-10 decision which treated missing data as non-blocking.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed test_ambiguity_does_not_cause_rejection breaking after _make_market default change**
- **Found during:** Task 1 (TDD GREEN phase — running full test suite)
- **Issue:** `TestAmbiguityWarning::test_ambiguity_does_not_cause_rejection` builds `MarketData` directly without `spread=`, defaulting to `None` in `MarketData`. With the fail-closed change, this caused `passed=False` instead of `True`, breaking the test's intended ambiguity-only behavior.
- **Fix:** Added `spread=0.03` to the `MarketData()` constructor in that test so only the ambiguity warning fires
- **Files modified:** `tests/test_filters.py`
- **Verification:** All 53 filter tests pass after fix
- **Committed in:** `c8dac23` (Task 1 commit)

---

**Total deviations:** 1 auto-fixed (Rule 1 - bug)
**Impact on plan:** Fix was directly caused by the spread=None behavior change. No scope creep.

## Issues Encountered

None beyond the auto-fixed test above.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- TQG-01 (fail-closed spread filter) and TQG-02 (MAX_OPEN_POSITIONS=20) are both satisfied
- Phase 26 Plan 01 is complete; remaining plans in Phase 26 (if any) can proceed

## Self-Check: PASSED

All files confirmed present. Both task commits verified in git log.

---
*Phase: 26-trade-quality-guards*
*Completed: 2026-04-06*
