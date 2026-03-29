---
phase: 07-react-dashboard
plan: "02"
subsystem: ui
tags: [react, typescript, tanstack-table, tanstack-query, tailwind]

# Dependency graph
requires:
  - phase: 07-react-dashboard
    plan: "01"
    provides: Badge/StatCard components, api client, fmt utilities, App.tsx skeleton
provides:
  - MarketsTable with TanStack Table v8 sorting and positive-edge green highlighting
  - RecommendationsPanel with confidence/status/side badges and expandable reasoning
  - WhalePanel with ALIGNED/OPPOSED/NO REC alignment badges cross-referencing active recs
  - PortfolioPanel with entry/current price and signed P&L coloring
  - App.tsx wired to render all four data panels replacing placeholders
affects: [07-react-dashboard wave 2 remaining plans]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "TanStack Table v8: useReactTable with getCoreRowModel + getSortedRowModel, ColumnDef<T>[] with columnHelper"
    - "Default sorting state via useState<SortingState> initialized to [{ id: 'edge', desc: true }]"
    - "Alignment badge pattern: cross-reference two useQuery results to compute per-row derived state"
    - "PortfolioPanel takes positions as prop (not its own useQuery) to avoid double-fetching already-loaded data"
    - "Expandable rows via useState<number | null> tracking expanded ID, toggle on row click"

key-files:
  created:
    - dashboard/src/components/MarketsTable.tsx
    - dashboard/src/components/RecommendationsPanel.tsx
    - dashboard/src/components/WhalePanel.tsx
    - dashboard/src/components/PortfolioPanel.tsx
  modified:
    - dashboard/src/App.tsx

key-decisions:
  - "PortfolioPanel accepts positions prop from App instead of its own useQuery to avoid double-fetching /api/portfolio"
  - "WhalePanel uses JSX.Element (ReactElement) typed alignmentBadge local variable for clear branch logic over conditional JSX"
  - "MarketsTable sortingFn handles null edge by treating null as -Infinity so null-edge rows sort below positive-edge rows"

# Metrics
duration: 10min
completed: 2026-03-29
---

# Phase 7 Plan 02: Data Panel Components Summary

**Four trading-terminal data panels: TanStack Table markets view with edge sorting/highlighting, recommendation cards with badges and expandable reasoning, whale trades with cross-referenced alignment badges, and open positions with signed P&L coloring**

## Performance

- **Duration:** ~10 min
- **Started:** 2026-03-29T14:00:00Z
- **Completed:** 2026-03-29T14:10:00Z
- **Tasks:** 2
- **Files modified:** 5

## Accomplishments

- Created MarketsTable using TanStack Table v8 with sortable columns (default: edge descending), green border/background highlight for positive-edge rows, and edge badges
- Created RecommendationsPanel with per-row confidence/side/status badges and click-to-expand AI reasoning (useState<number | null>)
- Created WhalePanel fetching both whales and recommendations, computing ALIGNED/OPPOSED/NO REC badge per trade by cross-referencing active recommendations on condition_id
- Created PortfolioPanel accepting positions prop from App.tsx (avoids double fetch), showing entry/current price with green/red signed P&L
- Updated App.tsx to import and render all four panels replacing Row 4, Row 5, and Row 6 placeholders

## Task Commits

Each task was committed atomically:

1. **Task 1: Markets table and recommendations panel** - `cef6e42` (feat)
2. **Task 2: Whale panel, portfolio panel, and App.tsx wiring** - `065173d` (feat)

**Plan metadata:** _(docs commit follows)_

## Files Created/Modified

- `dashboard/src/components/MarketsTable.tsx` - TanStack Table v8, sortable columns, green row highlight for positive edge, 60s auto-refresh via useQuery
- `dashboard/src/components/RecommendationsPanel.tsx` - Recommendation list with ConfidenceBadge/StatusBadge/side Badge, expandable reasoning toggle, sorted newest-first
- `dashboard/src/components/WhalePanel.tsx` - Compact whale trade list (20 most recent), ALIGNED/OPPOSED/NO REC alignment badges, relative time formatting
- `dashboard/src/components/PortfolioPanel.tsx` - Open positions table with entry/current price, green/red unrealized P&L, accepts positions prop
- `dashboard/src/App.tsx` - Imports all four panels, replaces placeholder divs with real components, passes portfolio.open_positions to PortfolioPanel

## Decisions Made

- PortfolioPanel accepts `positions: PositionOut[]` prop from App.tsx (which already fetches /api/portfolio) instead of running its own useQuery — avoids double-fetching the same endpoint
- WhalePanel declares `let alignmentBadge: ReactElement` and uses if/else branches for ALIGNED/OPPOSED/NO REC to keep logic explicit and type-safe
- MarketsTable `sortingFn` maps null edge to `-Infinity` so null-edge markets always sort below positive-edge markets when sorted descending

## Deviations from Plan

### Pre-existing Plan 03 Components

**Found during:** Task 2 App.tsx update

**Issue:** App.tsx had already been modified by Plan 07-03 execution to include PnlChart, CalibrationChart, and ScanButton imports (commits `b3e7e6d` and `d98ccae` preceded this plan's execution in the git log).

**Fix:** Preserved the Plan 03 chart/scan imports while adding the four Plan 02 panel imports and replacing the placeholder divs. Build succeeded with all components in place.

**Files modified:** `dashboard/src/App.tsx`

**Commit:** `065173d` (included in Task 2 commit)

---

### Linter: JSX.Element -> ReactElement in WhalePanel

**Found during:** Task 2 WhalePanel

**Issue:** Linter replaced implicit `JSX.Element` annotation with `import type { ReactElement }` from React for the `alignmentBadge` local variable.

**Fix:** Accepted linter change — ReactElement is the correct explicit type. No behavior change.

**Files modified:** `dashboard/src/components/WhalePanel.tsx`

## Issues Encountered

None — TypeScript compiled with zero errors; production build succeeded.

## Verification

- `npx tsc --noEmit`: Zero type errors
- `npm run build`: Build succeeded in 262ms, no errors (bundle size warning is expected for Recharts + TanStack)

## Next Phase Readiness

- All four data panels render live API data when FastAPI backend is running
- Markets table is sortable by clicking any column header (edge sorted desc by default)
- Positive-edge rows visually distinct with green left border and background tint
- Recommendation rows expand to show AI reasoning on click
- Whale panel shows ALIGNED/OPPOSED/NO REC badge per trade
- Plan 03 (charts and scan button) is already wired into App.tsx and ready

---
*Phase: 07-react-dashboard*
*Completed: 2026-03-29*

## Self-Check: PASSED

- FOUND: dashboard/src/components/MarketsTable.tsx
- FOUND: dashboard/src/components/RecommendationsPanel.tsx
- FOUND: dashboard/src/components/WhalePanel.tsx
- FOUND: dashboard/src/components/PortfolioPanel.tsx
- FOUND: .planning/phases/07-react-dashboard/07-02-SUMMARY.md
- FOUND commit: cef6e42
- FOUND commit: 065173d
