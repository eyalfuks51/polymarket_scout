# Phase 6: FastAPI Backend - Context

**Gathered:** 2026-03-29
**Status:** Ready for planning

<domain>
## Phase Boundary

Read-only FastAPI server exposing all portfolio, market, and performance data from SQLite — enabling the React dashboard (Phase 7) and curl-based manual inspection. One write endpoint (POST /api/scan) triggers the full daily pipeline as a background task.

</domain>

<decisions>
## Implementation Decisions

### Response Shape & Pagination
- Bare JSON arrays for list endpoints (/markets, /recommendations, /whales, /portfolio/history) — no envelope wrapper
- No pagination — data volumes are small for a personal tool (hundreds of rows max)
- /api/portfolio/history returns all PortfolioSnapshotRow entries (dashboard filters client-side if needed)

### Data Joining
- /api/markets joins latest MarketSnapshotRow prices (yes_price, no_price) and edge into each market object — dashboard gets everything in one call
- /api/recommendations joins market question text from MarketRow — displays "Will X happen? — YES @ 0.65" without extra lookup
- /api/portfolio includes open positions array inline (with market question joined) — balance, totals, AND positions in one response
- /api/whales joins market question text for each whale trade

### Scan Trigger (POST /api/scan)
- Fire-and-forget: returns 202 Accepted immediately with run_id and status
- Runs full daily pipeline (scan + analyze + trade + update + notify) via run_daily() in background task
- Reject concurrent scans: return 409 Conflict if a scan is already running
- In-memory scan status tracking only (dict with current/last run) — no DB persistence, lost on restart

### Endpoint Design
- GET /api/markets — all scanned markets with latest prices and edge scores
- GET /api/recommendations — all recommendations; optional ?status=active filter
- GET /api/portfolio — current balance, unrealized/realized P&L, ROI, open positions array
- GET /api/portfolio/history — all portfolio snapshots for time-series chart
- GET /api/performance — win rate, avg edge, ROI, total trades, calibration buckets array (pre-computed via CalibrationTracker.compute_buckets())
- GET /api/whales — recent whale trades across all markets
- POST /api/scan — trigger full pipeline, returns 202
- GET /api/scan/{run_id}/status — check scan progress

### Server Startup & Config
- `scout serve` CLI subcommand (extends existing Click group in scout/cli/bridge.py)
- Runs uvicorn programmatically with --port (default 8000) and --host (default 127.0.0.1) options
- Server and scheduler run as separate processes — SQLite WAL mode handles concurrent access
- CORS allows localhost:5173 (Vite dashboard default)

### Project Structure
- New package: scout/api/__init__.py (create_app factory, CORS middleware) + scout/api/routes.py (all endpoint handlers)
- Follows existing pattern: scout/cli/, scout/trading/, scout/notifications/

### Claude's Discretion
- Pydantic response model definitions
- SQLAlchemy query patterns for joins (subquery vs eager load)
- Background task implementation (FastAPI BackgroundTasks vs asyncio.create_task)
- Error response format and HTTP status codes for edge cases
- Exact CORS middleware configuration

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `scout.db.engine.get_session()` — SQLAlchemy session factory, used by all data access
- `scout.db.models.*Row` — all 8 ORM models already defined (MarketRow, MarketSnapshotRow, RecommendationRow, TradeRow, PositionRow, PortfolioSnapshotRow, CalibrationLogRow, WhaleTradeRow)
- `scout.cli.daily.run_daily()` — async pipeline orchestrator for POST /api/scan background task
- `scout.trading.calibration.CalibrationTracker.compute_buckets()` — pre-computed calibration data for /api/performance
- `scout.trading.portfolio.PortfolioManager` — mark_to_market, check_resolutions, take_snapshot
- `scout.cli.bridge` — existing Click group to extend with `scout serve`

### Established Patterns
- SQLAlchemy ORM with `get_session()` for all DB access
- Skip-and-continue error handling (never crash the pipeline)
- Click CLI group at scout/cli/bridge.py — module-level helpers before Click commands
- Async httpx for API calls with @with_retry() decorator
- Dataclass config with SCOUT_* env var overrides

### Integration Points
- `scout.db.engine.get_session()` — API routes create sessions per request
- `scout.cli.daily.run_daily()` — POST /api/scan delegates to this
- `scout.trading.calibration.CalibrationTracker` — /api/performance calls compute_buckets()
- `scout.config.Settings` — may need SCOUT_API_PORT, SCOUT_API_HOST env vars
- `scout.cli.bridge` — add `scout serve` subcommand

</code_context>

<specifics>
## Specific Ideas

- Dashboard-first design: every endpoint returns exactly what the Phase 7 React dashboard panel needs in one call (no client-side joins)
- Whale endpoint is standalone (not nested under markets) because Phase 7 has a dedicated whale panel
- Calibration data is pre-computed buckets inside /performance (not raw logs) because the dashboard just renders a chart
- `scout serve` matches existing CLI UX: `scout scan`, `scout run-daily`, `scout serve`

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope

</deferred>

---

*Phase: 06-fastapi-backend*
*Context gathered: 2026-03-29*
