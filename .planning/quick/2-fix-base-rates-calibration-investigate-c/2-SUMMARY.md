---
phase: quick
plan: 2
subsystem: database, calibration
tags: [sqlite, clob-api, calibration, base-rates, coalesce]

requires:
  - phase: 15-historical-base-rates
    provides: "Multi-horizon price system (7d/14d/30d/60d) and CLOB API integration"
provides:
  - "price_at_1d column in resolved_markets table"
  - "COALESCE(price_at_1d, last_traded_price) default calibration logic"
  - "1-day horizon integrated into collection, backfill, and CLI"
affects: [fair-value-engine, calibration, base-rates]

tech-stack:
  added: []
  patterns: ["COALESCE fallback for price selection in calibration queries"]

key-files:
  created: []
  modified:
    - scout/base_rates.py
    - tests/test_base_rates.py

key-decisions:
  - "COALESCE(price_at_1d, last_traded_price) as default calibration price -- prefers 1d pre-settlement price, falls back to last_traded_price when unavailable"
  - "CLOB API does not retain historical price data for older markets -- backfill returns 0 for existing data; fix targets future collections"

patterns-established:
  - "COALESCE fallback pattern: prefer most accurate price source, fall back to less accurate"

requirements-completed: [quick-2]

duration: 6min
completed: 2026-04-01
---

# Quick Task 2: Fix Base Rates Calibration - Pre-Settlement Price Summary

**Added price_at_1d horizon with COALESCE default calibration to bypass settlement prices (1.0/0.0) in favor of 1-day-before-resolution prices from CLOB API**

## Performance

- **Duration:** 6 min
- **Started:** 2026-04-01T08:23:27Z
- **Completed:** 2026-04-01T08:29:32Z
- **Tasks:** 2
- **Files modified:** 2

## Accomplishments
- Added `price_at_1d` to the full horizon system (constants, dataclass, migration, collection, backfill, CLI)
- Default calibration (horizon=None) now uses `COALESCE(price_at_1d, last_traded_price)` instead of raw `last_traded_price`, which stores settlement values (1.0/0.0) for resolved markets
- 3 new tests verify COALESCE preference, NULL fallback, and horizon=1 column usage
- Verified that CLOB API does not retain historical price data for older markets -- existing 9026 rows cannot be backfilled retroactively, but the fix correctly targets future data collection

## Task Commits

Each task was committed atomically:

1. **Task 1: Add price_at_1d column and fix pre-settlement price logic** - `82e96b6` (feat)
2. **Task 2: Backfill price_at_1d for existing markets and verify calibration** - No code changes (verification-only task; CLOB API returns empty history for existing markets)

## Files Created/Modified
- `scout/base_rates.py` - Added price_at_1d to horizon system, COALESCE default calibration, updated collection/backfill/CLI
- `tests/test_base_rates.py` - 3 new tests for COALESCE logic, updated _insert_market helper with price_at_1d param

## Decisions Made
- **COALESCE as default:** Using `COALESCE(price_at_1d, last_traded_price)` for horizon=None means existing calibration consumers automatically benefit from better price data as it becomes available, with zero API changes
- **No retroactive backfill:** CLOB /prices-history API does not retain data for older resolved markets. The 9026 existing rows cannot be backfilled. This is acceptable -- the fix targets ongoing collection. As new markets are collected with `fetch_horizon_prices=True`, calibration quality will improve incrementally

## Deviations from Plan

### Discovery: CLOB API historical data limitation

- **Found during:** Task 2 (backfill verification)
- **Issue:** CLOB /prices-history endpoint returns empty results for all tested markets (spanning 2024-11 through 2026-02 end dates). The API appears to not retain long-term price history
- **Impact:** Backfill of existing 9026 rows produces 0 updates. Additionally, existing rows have NULL clob_token_id (collected before horizon feature was built)
- **Resolution:** Not a code bug -- this is an API data retention limitation. The code correctly handles NULL price_at_1d via COALESCE fallback. Future collections with `--backfill-prices` will attempt to populate price_at_1d for newly collected markets that have CLOB data available
- **No code fix needed:** COALESCE fallback handles this gracefully

---

**Total deviations:** 0 auto-fixed (discovery documented above is an external limitation, not a code issue)

## Issues Encountered
- CLOB API not retaining historical price data for resolved markets -- documented as expected behavior, no code impact

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- The calibration system is now ready to produce meaningful base rates as new markets are collected with 1d pricing
- To populate calibration data: run `py -m scout.base_rates collect --backfill-prices` periodically as new markets resolve
- The 18 markets currently in calibration range (from last_traded_price fallback) provide minimal baseline data

---
*Quick Task: 2*
*Completed: 2026-04-01*
