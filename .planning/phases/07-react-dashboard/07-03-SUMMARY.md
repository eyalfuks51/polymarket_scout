---
phase: 07-react-dashboard
plan: "03"
subsystem: ui
tags: [react, recharts, tanstack-query, typescript, dashboard, charts]

requires:
  - phase: 07-react-dashboard-01
    provides: "StatCard component, api client, type definitions (SnapshotOut, PerformanceOut)"
  - phase: 06-fastapi-backend
    provides: "POST /api/scan, GET /api/scan/{id}/status, /api/portfolio/history, /api/performance"

provides:
  - PnlChart: Recharts LineChart rendering cumulative ROI over time with empty state
  - CalibrationChart: Recharts ScatterChart plotting predicted vs actual probability with diagonal reference
  - ScanButton: Trigger button with scanning/idle state using useScan hook
  - useScan hook: POST /api/scan + 2s polling + query invalidation on completion

affects: [07-react-dashboard-02]

tech-stack:
  added: []
  patterns:
    - "useQuery with refetchInterval: 60_000 for auto-refresh charts"
    - "setInterval polling in useScan with cleanup on unmount via useEffect return"
    - "queryClient.invalidateQueries() to refresh all panels after scan"
    - "Empty state guard before rendering charts to handle no-data gracefully"

key-files:
  created:
    - dashboard/src/components/PnlChart.tsx
    - dashboard/src/components/CalibrationChart.tsx
    - dashboard/src/components/ScanButton.tsx
    - dashboard/src/hooks/useScan.ts
  modified:
    - dashboard/src/App.tsx
    - dashboard/src/components/WhalePanel.tsx

key-decisions:
  - "Tooltip formatter typed as ValueType union guard (typeof value !== 'number') to satisfy Recharts v3 Formatter type"
  - "useScan uses intervalRef (useRef) to persist interval ID across renders without triggering re-renders"
  - "ReferenceLine segment prop [{x:0,y:0},{x:1,y:1}] draws perfect calibration diagonal in ScatterChart"

patterns-established:
  - "Chart wrapper: <div className='h-48'> parent required for ResponsiveContainer explicit height"
  - "Empty state rendered before chart when data array is empty or below threshold"

requirements-completed: [DASH-04, DASH-06, CAL-03]

duration: 3min
completed: 2026-03-29
---

# Phase 07 Plan 03: React Dashboard Charts and Scan Trigger Summary

**Recharts PnlChart (ROI line) and CalibrationChart (predicted vs actual scatter with diagonal) plus useScan polling hook and ScanButton wired into App.tsx**

## Performance

- **Duration:** 3 min
- **Started:** 2026-03-29T13:47:49Z
- **Completed:** 2026-03-29T13:50:36Z
- **Tasks:** 2
- **Files modified:** 6

## Accomplishments
- PnlChart renders cumulative ROI over time from /api/portfolio/history with blue-400 line, dark grid, and empty state
- CalibrationChart renders scatter plot of predicted vs actual probability with y=x reference diagonal and guards for <5 data points
- useScan custom hook triggers POST /api/scan, polls GET /api/scan/{id}/status every 2s, invalidates all queries on completion
- ScanButton renders "Scan Markets"/"Scanning..." states and wires into App.tsx header replacing the disabled placeholder

## Task Commits

Each task was committed atomically:

1. **Task 1: P&L chart, calibration chart, and scan button** - `b3e7e6d` (feat)
2. **Task 2: Wire charts and scan button into App.tsx** - `d98ccae` (feat)

**Plan metadata:** (docs commit — see below)

## Files Created/Modified
- `dashboard/src/components/PnlChart.tsx` - Recharts LineChart for cumulative ROI over time
- `dashboard/src/components/CalibrationChart.tsx` - Recharts ScatterChart for predicted vs actual probability
- `dashboard/src/components/ScanButton.tsx` - Trigger button using useScan hook
- `dashboard/src/hooks/useScan.ts` - POST scan, 2s polling, query invalidation on completion
- `dashboard/src/App.tsx` - Replaced placeholder scan button and Row 3 chart placeholders
- `dashboard/src/components/WhalePanel.tsx` - Fixed pre-existing JSX.Element build error

## Decisions Made
- Tooltip formatter in CalibrationChart uses runtime type guard (`typeof value !== 'number'`) to satisfy Recharts v3's `ValueType | undefined` generic signature
- useScan uses `useRef<ReturnType<typeof setInterval>>` to hold interval ID (avoids state re-renders) with cleanup in useEffect return
- ReferenceLine uses `segment` prop with `[{x:0,y:0},{x:1,y:1}]` to draw perfect calibration diagonal (Recharts v3 API)

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] CalibrationChart Tooltip formatter type error**
- **Found during:** Task 1 (CalibrationChart.tsx)
- **Issue:** `formatter={(value: number) => ...}` rejected by Recharts v3 Formatter type which has `ValueType | undefined` parameter
- **Fix:** Added `if (typeof value !== 'number') return String(value)` guard before percentage formatting
- **Files modified:** dashboard/src/components/CalibrationChart.tsx
- **Verification:** `npm run build` passes with zero TypeScript errors
- **Committed in:** b3e7e6d (Task 1 commit)

**2. [Rule 1 - Bug] WhalePanel.tsx JSX.Element namespace error**
- **Found during:** Task 2 (final build verification)
- **Issue:** Pre-existing `let alignmentBadge: JSX.Element` caused `TS2503: Cannot find namespace 'JSX'` blocking build
- **Fix:** Added `import type { ReactElement } from 'react'`, replaced `JSX.Element` with `ReactElement`
- **Files modified:** dashboard/src/components/WhalePanel.tsx
- **Verification:** `npm run build` passes
- **Committed in:** d98ccae (Task 2 commit)

---

**Total deviations:** 2 auto-fixed (2 Rule 1 bugs)
**Impact on plan:** Both fixes required for build success. WhalePanel was a pre-existing error introduced by Plan 02; fixing it unblocked the final build. No scope creep.

## Issues Encountered
- Recharts v3 Tooltip Formatter generic is stricter than v2 — requires handling `undefined` value case explicitly

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- Plan 03 complete: PnlChart, CalibrationChart, ScanButton, useScan all functional
- Rows 4-6 in App.tsx still show placeholders (Panel placeholder) — Plan 02 (RecommendationsPanel, MarketsTable, WhalePanel, PortfolioPanel) must complete those sections
- Dashboard builds and compiles cleanly; ready for Plan 02 integration

---
*Phase: 07-react-dashboard*
*Completed: 2026-03-29*
