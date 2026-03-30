---
phase: 06-fastapi-backend
plan: "01"
subsystem: api
tags: [fastapi, uvicorn, pydantic, sqlalchemy, cors, sqlite]

# Dependency graph
requires:
  - phase: 03-paper-trading-engine
    provides: PortfolioSnapshotRow, PositionRow, TradeRow, CalibrationTracker
  - phase: 02-analysis-pipeline
    provides: RecommendationRow, WhaleTradeRow, MarketRow, MarketSnapshotRow
  - phase: 01-foundation
    provides: ORM models, get_session, Base, database engine

provides:
  - FastAPI app factory (create_app) with CORSMiddleware
  - GET /api/markets with latest snapshot prices and active recommendation edge
  - GET /api/recommendations with market question join; ?status filter
  - GET /api/portfolio with inline open positions including market question
  - GET /api/portfolio/history with all snapshots ordered by snapshot_at
  - GET /api/performance with aggregated stats and calibration buckets
  - GET /api/whales with market question join, limit 100
  - Module-level app instance for uvicorn

affects: [07-react-dashboard]

# Tech tracking
tech-stack:
  added:
    - fastapi>=0.115,<1.0
    - uvicorn>=0.30
  patterns:
    - db_session generator dependency with try/finally close
    - Pydantic response models with ConfigDict(from_attributes=True) for ORM
    - Subquery join pattern for latest snapshot per market (reused from bridge.py)
    - Manual object construction for cross-table response models (no ORM relationships needed)
    - StaticPool for SQLite in-memory test isolation across threads

key-files:
  created:
    - scout/api/__init__.py
    - scout/api/routes.py
    - tests/test_api.py
  modified:
    - pyproject.toml

key-decisions:
  - "StaticPool with check_same_thread=False required for SQLite in-memory tests because TestClient runs requests in separate thread from test setup"
  - "Edge lookup uses dict from active recommendations rather than ORM join to avoid complex three-way join in markets endpoint"
  - "FastAPI dependency_overrides keyed on function identity; tests import db_session directly from scout.api.routes for correct override"

patterns-established:
  - "StaticPool pattern: all in-memory SQLite test engines use StaticPool + check_same_thread=False for thread-safe table visibility"
  - "App factory pattern: create_app() returns configured FastAPI instance; module-level app = create_app() for uvicorn"

requirements-completed: [API-01, API-02, API-03, API-04, API-05]

# Metrics
duration: 4min
completed: 2026-03-29
---

# Phase 6 Plan 01: FastAPI Backend Summary

**FastAPI app with 6 read-only GET endpoints exposing markets, recommendations, portfolio, history, performance, and whale trades from SQLite via Pydantic response models with CORS for localhost:5173**

## Performance

- **Duration:** 4 min
- **Started:** 2026-03-29T10:58:08Z
- **Completed:** 2026-03-29T11:02:35Z
- **Tasks:** 1 (TDD)
- **Files modified:** 4

## Accomplishments

- FastAPI app factory with CORSMiddleware for localhost:5173 allowing GET and POST
- All 6 GET endpoint handlers with proper SQLAlchemy joins and Pydantic response models
- db_session dependency injection pattern for testable session management
- 23 tests covering all endpoints, CORS headers, ?status filter, and empty DB defaults

## Task Commits

Each task was committed atomically:

1. **Task 1 (TDD RED): Failing tests** - `be661f8` (test)
2. **Task 1 (TDD GREEN): FastAPI app + routes** - `c40a7d1` (feat)

**Plan metadata:** committed with final docs commit

_Note: TDD tasks have multiple commits (test → feat)_

## Files Created/Modified

- `scout/api/__init__.py` - create_app() factory with CORSMiddleware and router include
- `scout/api/routes.py` - All 6 GET handlers, Pydantic models, db_session dependency
- `tests/test_api.py` - 23 tests covering all endpoints with seeded and empty DB fixtures
- `pyproject.toml` - Added fastapi>=0.115,<1.0 and uvicorn>=0.30 dependencies

## Decisions Made

- **StaticPool for tests:** SQLite in-memory databases use per-thread connections with the default pool. TestClient runs request handlers in a separate thread, so tables created in the test thread are invisible. StaticPool with `check_same_thread=False` ensures all threads share the same in-memory connection.
- **Dict-based edge lookup:** The markets endpoint uses a separate query to build an edge dict from active recommendations rather than a three-way join. Simpler SQL, same result.
- **Manual model construction:** Response models for endpoints needing data from two tables (e.g. PositionOut needs `question` from MarketRow) are built manually rather than using ORM relationships, keeping models free of SQLAlchemy coupling.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed test engine thread isolation with StaticPool**
- **Found during:** Task 1 GREEN (first test run after implementing routes)
- **Issue:** Tests failed with "no such table: markets" because SQLite in-memory uses per-thread connections; TestClient executes in a worker thread that gets a fresh empty DB
- **Fix:** Added `poolclass=StaticPool, connect_args={"check_same_thread": False}` to test engine factory
- **Files modified:** tests/test_api.py
- **Verification:** All 23 tests pass
- **Committed in:** c40a7d1 (Task 1 GREEN commit)

**2. [Rule 1 - Bug] Fixed ruff UP035 lint error in routes.py**
- **Found during:** Task 1 verification (ruff check)
- **Issue:** `from typing import Generator` instead of `from collections.abc import Generator` (UP035 rule)
- **Fix:** Changed import to `from collections.abc import Generator`
- **Files modified:** scout/api/routes.py
- **Verification:** `ruff check scout/api/` reports no errors
- **Committed in:** c40a7d1 (included before final commit)

---

**Total deviations:** 2 auto-fixed (both Rule 1 bugs)
**Impact on plan:** Both fixes necessary for test correctness and code quality. No scope creep.

## Issues Encountered

- Python executable discovery on Windows required using `uv run` instead of direct `python` or `pip` calls — standard project pattern already established.

## User Setup Required

None - no external service configuration required. FastAPI app runs locally with existing SQLite database.

## Next Phase Readiness

- `from scout.api import app` works for uvicorn: `uvicorn scout.api:app --reload`
- All 6 endpoints return correctly shaped JSON for React dashboard consumption
- CORS configured for `http://localhost:5173` (Vite default dev server)
- Phase 7 (React dashboard) can start consuming endpoints immediately

---
*Phase: 06-fastapi-backend*
*Completed: 2026-03-29*
