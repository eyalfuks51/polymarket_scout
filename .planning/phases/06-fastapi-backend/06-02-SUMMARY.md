---
phase: 06-fastapi-backend
plan: "02"
subsystem: api
tags: [fastapi, background-tasks, uvicorn, scan-trigger, cli]

# Dependency graph
requires:
  - phase: 06-fastapi-backend
    plan: "01"
    provides: FastAPI app factory, router, db_session dependency
  - phase: 04-cli-and-scheduler
    provides: run_daily_async pipeline entry point

provides:
  - POST /api/scan (202 accepted or 409 conflict)
  - GET /api/scan/{run_id}/status (running/complete/error/404)
  - _scan_state module-level dict for concurrent scan guard
  - _run_scan_pipeline background task (deferred run_daily_async import)
  - scout serve CLI command (uvicorn on configurable host:port)

affects: [07-react-dashboard]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - FastAPI BackgroundTasks dependency for non-blocking scan trigger
    - Module-level _scan_state dict as in-process scan lock (running/run_id/last_run)
    - Deferred import inside async function body to avoid circular import at module load
    - Deferred import inside CLI command body to avoid circular import at CLI startup

key-files:
  created: []
  modified:
    - scout/api/routes.py
    - scout/cli/bridge.py
    - tests/test_api.py

key-decisions:
  - "BackgroundTasks (not asyncio.create_task) used per research recommendation; FastAPI awaits the task after response is sent, so the response is non-blocking"
  - "run_daily_async imported inside _run_scan_pipeline body (deferred) to prevent circular import: routes.py -> daily.py -> bridge.py -> routes.py at module load time"
  - "scout.api app imported inside serve() command body (deferred) for same circular import reason"
  - "_scan_state as module-level dict (mutable in-place) allows tests to manipulate state directly via import reference"

requirements-completed: [API-06]

# Metrics
duration: 3min
completed: 2026-03-29
---

# Phase 6 Plan 02: Scan Trigger Endpoints and Serve Command Summary

**POST /scan with background task execution and concurrent-scan guard, GET /scan/{run_id}/status polling endpoint, and scout serve CLI command to launch uvicorn — completing the FastAPI API**

## Performance

- **Duration:** 3 min
- **Started:** 2026-03-29T11:18:43Z
- **Completed:** 2026-03-29T11:22:58Z
- **Tasks:** 1 (TDD)
- **Files modified:** 3

## Accomplishments

- `_scan_state` module-level dict with running/run_id/last_run keys acts as in-process scan lock
- `_run_scan_pipeline` async background task with deferred `run_daily_async` import to avoid circular imports
- POST /api/scan returns 202 with generated UUID run_id when idle; returns 409 when already running
- GET /api/scan/{run_id}/status returns running (active scan), complete/error (from last_run), or 404 (unknown)
- `scout serve` CLI command with `--host` and `--port` options; deferred `from scout.api import app` import
- 7 new tests (30 total), all passing; no regressions from Plan 01's 23 tests

## Task Commits

Each TDD phase committed atomically:

1. **Task 1 (TDD RED): Failing tests** - `eb9cba9` (test)
2. **Task 1 (TDD GREEN): Scan endpoints + serve command** - `3cda4fe` (feat)

## Files Created/Modified

- `scout/api/routes.py` - Added `_scan_state`, `_run_scan_pipeline`, `POST /scan`, `GET /scan/{run_id}/status`
- `scout/cli/bridge.py` - Added `import uvicorn` at top level and `serve` command
- `tests/test_api.py` - Added `scan_client` fixture, `TestPostScan`, `TestGetScanStatus`, `TestServeCommand`

## Decisions Made

- **BackgroundTasks dependency:** Used FastAPI's `BackgroundTasks` parameter injection instead of `asyncio.create_task()`. FastAPI awaits background tasks after the response is sent — the response is non-blocking and the task runs in the same event loop iteration.
- **Deferred run_daily_async import:** `run_daily_async` is imported inside `_run_scan_pipeline` body rather than at module top. This prevents a circular import chain: `routes.py` → `daily.py` → `bridge.py` → `scout.api` at startup.
- **Deferred app import in serve():** `from scout.api import app` is inside the `serve()` function body, same pattern as `run-daily` command already uses for `run_daily_async`.
- **_scan_state as mutable dict:** Module-level `dict` is mutable in-place, so test fixtures can import it and modify it directly for test setup/teardown without needing to mock module attributes.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

- Pre-existing E501 ruff lint errors in `bridge.py` lines 248, 257, 384 — not caused by this plan's changes, scope boundary respected, logged as pre-existing.

## User Setup Required

None - `scout serve` starts uvicorn locally. Run `scout serve --host 127.0.0.1 --port 8000` to start the API server.

## Next Phase Readiness

- Full API now operational: 6 GET endpoints + POST /scan + GET /scan/{run_id}/status
- `uvicorn scout.api:app --reload` or `scout serve` both work
- POST /scan triggers async daily pipeline without blocking; React dashboard can poll status
- Phase 7 (React dashboard) can consume all endpoints immediately

---
*Phase: 06-fastapi-backend*
*Completed: 2026-03-29*
