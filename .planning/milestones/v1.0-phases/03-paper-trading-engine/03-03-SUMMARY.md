---
phase: 03-paper-trading-engine
plan: "03"
subsystem: api
tags: [pydantic, httpx, gamma-api, polymarket, paper-trading]

# Dependency graph
requires:
  - phase: 03-paper-trading-engine
    provides: "PortfolioManager.check_resolutions() in portfolio.py that calls fetch_market_by_condition and reads market.winning_outcome"
provides:
  - "GammaClient.fetch_market_by_condition(condition_id) method querying GET /markets?condition_id={id}"
  - "Market.winning_outcome: str | None = None field on pydantic model"
  - "Tests using real Market objects so missing fields cause test failures"
affects:
  - 04-scheduler
  - 06-fastapi

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Gap closure: add missing API method and model field required by already-written portfolio resolution logic"
    - "TDD for API client extension: RED tests expose AttributeError, GREEN adds implementation"
    - "Use real pydantic model objects in tests instead of MagicMock to ensure field-level correctness"

key-files:
  created: []
  modified:
    - scout/models.py
    - scout/clients/gamma.py
    - tests/test_gamma.py
    - tests/test_portfolio.py

key-decisions:
  - "fetch_market_by_condition does not use in-memory cache — resolution checks need fresh data, not stale 5-minute TTL results"
  - "winning_outcome defaults to None (not empty string) to cleanly distinguish active vs resolved markets in boolean checks"

patterns-established:
  - "Resolution flow: fetch_market_by_condition returns Market | None, caller checks market.active before reading market.winning_outcome"

requirements-completed: [PAPER-04, CAL-01]

# Metrics
duration: 12min
completed: 2026-03-29
---

# Phase 3 Plan 03: Gap Closure — Market Resolution Attributes Summary

**Added `fetch_market_by_condition` to GammaClient and `winning_outcome` to Market pydantic model, closing the AttributeError gap that would crash production resolution checks despite all tests passing**

## Performance

- **Duration:** 12 min
- **Started:** 2026-03-29T06:07:00Z
- **Completed:** 2026-03-29T06:19:12Z
- **Tasks:** 2
- **Files modified:** 4

## Accomplishments
- Added `GammaClient.fetch_market_by_condition(condition_id)` method that queries `GET /markets?condition_id={id}` without caching, returning `Market | None`
- Added `winning_outcome: str | None = None` to the Market pydantic model, matching the Gamma API response field for resolved markets
- Updated all 4 `check_resolutions` tests to use real `Market` model instances instead of `MagicMock`, ensuring missing fields would cause test failures rather than silently passing
- 80 phase tests all pass after changes

## Task Commits

Each task was committed atomically:

1. **Task 1: Add winning_outcome to Market model and fetch_market_by_condition to GammaClient** - `3fd80a9` (feat)
2. **Task 2: Update check_resolutions tests to use real Market objects** - `d22852e` (refactor)

**Plan metadata:** (docs commit follows)

_Note: Task 1 used TDD (RED tests first, then GREEN implementation)_

## Files Created/Modified
- `scout/models.py` - Added `winning_outcome: str | None = None` field to Market class
- `scout/clients/gamma.py` - Added `fetch_market_by_condition(condition_id)` async method with `@with_retry()` decorator
- `tests/test_gamma.py` - Added 7 new tests: `TestFetchMarketByCondition` (4 tests) and `TestMarketWinningOutcome` (3 tests)
- `tests/test_portfolio.py` - Replaced 4 MagicMock market objects in check_resolutions tests with real Market instances; added `from scout.models import Market` import

## Decisions Made
- `fetch_market_by_condition` does not use in-memory cache: resolution checks need fresh data, not stale 5-minute TTL results from `fetch_active_markets`
- `winning_outcome` defaults to `None` (not empty string) to cleanly distinguish active vs resolved markets in boolean checks

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
None.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- Phase 3 gap fully closed: `portfolio.py` lines 177 and 189 (`fetch_market_by_condition` and `market.winning_outcome`) will no longer raise `AttributeError` in production
- Requirements PAPER-04 (market resolution detection) and CAL-01 (calibration outcome filling) are fully production-ready
- Phase 4 (scheduler) can rely on complete and tested paper trading engine

---
*Phase: 03-paper-trading-engine*
*Completed: 2026-03-29*
