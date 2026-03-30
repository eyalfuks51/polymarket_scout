---
phase: 12-whale-tracker-restoration
plan: 01
subsystem: analysis
tags: [whale-tracker, polymarket-api, bug-fix, tdd, timestamp, httpx]

# Dependency graph
requires:
  - phase: 10-production-fixes
    provides: Core analysis pipeline and composite scoring with whale signal integration
provides:
  - Fixed whale tracker returning real whale trades from Polymarket Data API
  - Correct timestamp seconds comparison (not milliseconds)
  - Correct "asset" field mapping (not "asset_id")
  - Updated test suite matching real API response shape
affects: [composite-scoring, dashboard-whale-panel, 13-monitoring-alerts]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "API timestamp unit validation: always confirm seconds vs ms for external API fields"
    - "TDD RED-GREEN for bug fixes: write failing test proving the bug before fixing"

key-files:
  created: []
  modified:
    - scout/analysis/whale.py
    - tests/test_whale.py

key-decisions:
  - "Timestamp cutoff uses seconds (not milliseconds) — Polymarket Data API returns Unix seconds"
  - "Default min_trade_usd lowered from $10,000 to $5,000 — captures more real whale activity"
  - "Token ID read from 'asset' field matching real API schema (not legacy 'asset_id')"

patterns-established:
  - "Root cause documented in code comment at fix site for timestamp bug"
  - "Test helper _make_trade updated to use real API shape: numeric size/price, seconds timestamp, 'asset' field"

requirements-completed:
  - QUAL-02

# Metrics
duration: 15min
completed: 2026-03-30
---

# Phase 12 Plan 01: Whale Tracker Restoration Summary

**Two-bug fix restoring whale signal from zero to 100 live trades: timestamp unit mismatch (ms vs s) and wrong field name (asset_id vs asset) both silently discarded all whale data**

## Performance

- **Duration:** ~15 min
- **Started:** 2026-03-30T08:00:00Z
- **Completed:** 2026-03-30T08:15:00Z
- **Tasks:** 2
- **Files modified:** 2

## Accomplishments

- Fixed the root cause of zero whale data: timestamp cutoff was computed in milliseconds but API returns seconds, causing every trade to appear "too old" (1.77e9 < 1.77e12 always false)
- Fixed field name: `persist_whale_trades` now reads `trade.get("asset", "")` matching the real API instead of the non-existent `asset_id`
- Lowered default `min_trade_usd` from $10,000 to $5,000 to capture more real whale activity
- Live smoke test confirmed: 100 trades returned, $1.4M volume, aligned signal (yes=51, no=28)
- Updated test suite from 15 to 20 tests using real API data shape throughout

## Task Commits

Each task was committed atomically with TDD (RED then GREEN):

1. **Task 1 RED: Failing tests for timestamp and field name bugs** - `c4c0ddc` (test)
2. **Task 1 GREEN: Fix timestamp unit mismatch and asset field** - `7ec1b94` (fix)

_Task 2 (live smoke test) was verified via CLI — no code changes needed._

## Files Created/Modified

- `scout/analysis/whale.py` — Fixed timestamp seconds comparison, asset field mapping, lowered default min_trade_usd
- `tests/test_whale.py` — Updated `_make_trade` helper to real API shape; added 5 new regression tests (TestTimestampSecondsBugFix, TestAssetFieldBugFix)

## Decisions Made

- **Timestamp in seconds**: Polymarket Data API returns `timestamp` as Unix epoch seconds (e.g., 1774865440). Original code multiplied cutoff by 1000 creating a ms/s unit mismatch. Fixed to `.timestamp()` without `* 1000`.
- **Default min_trade_usd $5,000**: Community baseline for whale detection is $500-$1K; $5K is a reasonable signal-vs-noise middle ground.
- **Root cause comment**: Added inline code comment at the fix site explaining the ms vs s bug for future maintainers.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None. Both bugs were precisely identified in the plan. Fixes applied cleanly with all 20 tests passing.

## Live API Verification

```
Trades returned: 100
Sample: side=BUY, size=8486.78, ts=1774865798, asset=81697486240392901...
Signal: aligned=True, yes=51, no=28, vol=$1,435,399
```

The whale signal now contributes a non-zero value to composite scoring. The dashboard whale panel will populate on next scan.

## Next Phase Readiness

- Whale signal restored — Phase 13 monitoring/alerts can rely on whale data being present
- Dashboard whale panel will show entries on next full market scan
- No blockers

---
*Phase: 12-whale-tracker-restoration*
*Completed: 2026-03-30*
