---
phase: 34-whale-signal-integration
plan: "02"
subsystem: api, ui
tags: [fastapi, react, whale-signals, paper-trades, typescript, pydantic]

# Dependency graph
requires:
  - phase: 34-01
    provides: WhaleSignalResult dataclass + get_whale_signal_for_trade() async function
provides:
  - GET /paper-trades/whale-signals FastAPI endpoint returning list[WhaleSignalOut]
  - WhaleSignalOut TypeScript interface and api.paperTradeWhaleSignals() query function
  - Whales column in PaperTradesPanel open trade table with direction badge and count
affects:
  - dashboard, paper-trades UI, API surface

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "asyncio.run() in sync FastAPI route for fan-out async whale API calls"
    - "useQuery with 2-min refetchInterval for low-frequency whale signal polling"
    - "condition_id keyed Map lookup for O(1) trade-to-signal join in React"

key-files:
  created: []
  modified:
    - scout/api/routes.py
    - dashboard/src/types/api.ts
    - dashboard/src/api/client.ts
    - dashboard/src/components/PaperTradesPanel.tsx

key-decisions:
  - "asyncio.run() inside sync FastAPI route — consistent with existing scan pipeline pattern, no architectural change needed"
  - "Whale badge shows direction + dominant whale count (e.g. YES 3w) only when aligned=true — reduces noise for unaligned signals"
  - "2-min refetchInterval for whale signals — whale activity changes slowly, reduces API load vs real-time polling"

patterns-established:
  - "WhaleSignalOut Pydantic model mirrors WhaleSignalResult dataclass with no lookback_hours (not needed in API response)"
  - "Open-trade-only badge pattern: trade.status === 'open' && whale ? badge : dash"

requirements-completed: [WHALE-05]

# Metrics
duration: 20min
completed: 2026-04-08
---

# Phase 34 Plan 02: Whale Signal Integration — Dashboard Summary

**FastAPI GET /paper-trades/whale-signals endpoint + React PaperTradesPanel Whales column showing direction badge (YES/NO/none) with dominant whale count for each open paper trade**

## Performance

- **Duration:** ~20 min
- **Started:** 2026-04-08T18:20:00Z
- **Completed:** 2026-04-08T18:40:00Z
- **Tasks:** 3 (2 auto + 1 human-verify checkpoint)
- **Files modified:** 4

## Accomplishments
- Added WhaleSignalOut Pydantic model and GET /paper-trades/whale-signals endpoint to routes.py — fetches live whale signals for all open paper trades using asyncio.run() fan-out
- Added WhaleSignalOut TypeScript interface to types/api.ts and api.paperTradeWhaleSignals() query function to client.ts
- Updated PaperTradesPanel to fetch whale signals via useQuery (2-min refresh), build a condition_id lookup map, and render a Whales column with direction badge for open trades and dash for closed/resolved trades
- Human-verified: dashboard Whales column visible and rendering correctly, TypeScript compiles without errors

## Task Commits

Each task was committed atomically:

1. **Task 1: Add GET /paper-trades/whale-signals FastAPI endpoint** - `e66e2ba` (feat)
2. **Task 2: Update TypeScript types, API client, and PaperTradesPanel** - `809403d` (feat)
3. **Task 3: Human verify — whale signals visible in dashboard** - checkpoint approved (no code commit)

## Files Created/Modified
- `scout/api/routes.py` - Added WhaleSignalOut Pydantic model and /paper-trades/whale-signals endpoint
- `dashboard/src/types/api.ts` - Added WhaleSignalOut interface
- `dashboard/src/api/client.ts` - Added api.paperTradeWhaleSignals() query function
- `dashboard/src/components/PaperTradesPanel.tsx` - Added Whales column with direction badge and useQuery hook

## Decisions Made
- asyncio.run() inside the sync FastAPI route for whale signal fan-out — consistent with the existing scan pipeline pattern (asyncio.run(_run_scan_pipeline(...)) in background tasks); no async route handler needed
- Whale badge displays direction + dominant whale count only when aligned=true — unaligned signals just show the direction without count, reducing noise
- 2-minute refetchInterval chosen for whale signal polling — whale activity changes slowly enough that real-time polling would waste API quota

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
None

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- Whale signals are now fully visible in the dashboard for each open paper trade
- The complete whale signal integration (Plan 01 + Plan 02) is done: CLI whale-check command, reeval pipeline injection, and dashboard visibility
- Phase 34 complete — ready to advance to the next phase

---
*Phase: 34-whale-signal-integration*
*Completed: 2026-04-08*
