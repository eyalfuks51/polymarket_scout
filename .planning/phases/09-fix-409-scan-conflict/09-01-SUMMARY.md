---
phase: 09-fix-409-scan-conflict
plan: 01
subsystem: ui
tags: [react, typescript, fetch, error-handling, tailwind]

# Dependency graph
requires:
  - phase: 07-react-dashboard
    provides: useScan hook and ScanButton component foundation
provides:
  - ApiError class with typed status property for all fetch calls
  - checkOk wrapper propagating HTTP error details from JSON body
  - Error state in useScan with auto-dismiss and proper cleanup
  - Inline red error text in ScanButton for 409 and general failures
affects: [07-react-dashboard, 06-fastapi-backend]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - checkOk wrapper pattern for typed HTTP error propagation via ApiError class
    - Outer catch-only error handling (removed inner try/catch that silenced errors)
    - useRef-based timer cleanup pattern for auto-dismiss error messages

key-files:
  created: []
  modified:
    - dashboard/src/api/client.ts
    - dashboard/src/hooks/useScan.ts
    - dashboard/src/components/ScanButton.tsx

key-decisions:
  - "Remove inner try/catch in useScan that silenced errors before reaching outer catch"
  - "checkOk reads JSON body only on error path — success path returns Response unread to avoid body-already-used error"
  - "No warning icon or fade animation per research recommendation — inline red text only"

patterns-established:
  - "checkOk pattern: all fetch calls chain .then(checkOk).then(r => r.json()) for typed error propagation"
  - "ApiError instanceof check in catch blocks for 409 vs generic error differentiation"

requirements-completed: [API-06, DASH-04]

# Metrics
duration: 8min
completed: 2026-03-29
---

# Phase 9 Plan 01: Fix 409 Scan Conflict Summary

**409 conflict UX fixed: fetch now throws typed ApiError on non-2xx via checkOk wrapper, useScan shows 'Scan already running' or 'Scan failed' in red text with 5-second auto-dismiss**

## Performance

- **Duration:** 8 min
- **Started:** 2026-03-29T16:10:00Z
- **Completed:** 2026-03-29T16:18:00Z
- **Tasks:** 2
- **Files modified:** 3

## Accomplishments
- Added ApiError class (exported) and checkOk async helper to client.ts — all 8 endpoints now throw on non-2xx responses
- Collapsed inner try/catch in useScan that silently swallowed 409 errors; outer catch now differentiates 409 vs other errors
- ScanButton renders inline red error text below button with 5-second auto-dismiss and proper timer cleanup on unmount

## Task Commits

Each task was committed atomically:

1. **Task 1: Add ApiError class and checkOk wrapper to client.ts** - `a2374a3` (feat)
2. **Task 2: Add error state to useScan and render inline error in ScanButton** - `8c1ff8b` (feat)

**Plan metadata:** (docs commit follows)

## Files Created/Modified
- `dashboard/src/api/client.ts` - Added ApiError class, checkOk wrapper; all 8 endpoints use checkOk
- `dashboard/src/hooks/useScan.ts` - Added error/errorTimerRef state, collapsed inner try/catch, outer catch sets typed error message
- `dashboard/src/components/ScanButton.tsx` - Destructures error from useScan; wraps button in div; renders red-500 error text below

## Decisions Made
- Removed inner try/catch in useScan (lines 25-43) that caught errors before the outer catch — this was the root cause of silent 409 failures
- checkOk only reads JSON body on the error path; on success it returns Response unread so downstream .then(r => r.json()) can consume it (avoids "body already used" error)
- No animation or icon on error text per research recommendation — plain red text only

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- All 3 files modified as specified; TypeScript compiles without errors
- The fix is complete; no follow-up phases planned for this bug
- React Query consumers of non-scan endpoints now automatically surface HTTP errors via their built-in error handling (ApiError propagates through the promise chain)

---
*Phase: 09-fix-409-scan-conflict*
*Completed: 2026-03-29*
