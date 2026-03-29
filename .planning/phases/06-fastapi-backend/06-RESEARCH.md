# Phase 6: FastAPI Backend - Research

**Researched:** 2026-03-29
**Domain:** FastAPI, Pydantic v2, SQLAlchemy ORM queries, uvicorn programmatic startup, CORS, background tasks
**Confidence:** HIGH

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Response Shape & Pagination**
- Bare JSON arrays for list endpoints (/markets, /recommendations, /whales, /portfolio/history) — no envelope wrapper
- No pagination — data volumes are small for a personal tool (hundreds of rows max)
- /api/portfolio/history returns all PortfolioSnapshotRow entries (dashboard filters client-side if needed)

**Data Joining**
- /api/markets joins latest MarketSnapshotRow prices (yes_price, no_price) and edge into each market object — dashboard gets everything in one call
- /api/recommendations joins market question text from MarketRow — displays "Will X happen? — YES @ 0.65" without extra lookup
- /api/portfolio includes open positions array inline (with market question joined) — balance, totals, AND positions in one response
- /api/whales joins market question text for each whale trade

**Scan Trigger (POST /api/scan)**
- Fire-and-forget: returns 202 Accepted immediately with run_id and status
- Runs full daily pipeline (scan + analyze + trade + update + notify) via run_daily_async() in background task
- Reject concurrent scans: return 409 Conflict if a scan is already running
- In-memory scan status tracking only (dict with current/last run) — no DB persistence, lost on restart

**Endpoint Design**
- GET /api/markets — all scanned markets with latest prices and edge scores
- GET /api/recommendations — all recommendations; optional ?status=active filter
- GET /api/portfolio — current balance, unrealized/realized P&L, ROI, open positions array
- GET /api/portfolio/history — all portfolio snapshots for time-series chart
- GET /api/performance — win rate, avg edge, ROI, total trades, calibration buckets array (pre-computed via CalibrationTracker.compute_buckets())
- GET /api/whales — recent whale trades across all markets
- POST /api/scan — trigger full pipeline, returns 202
- GET /api/scan/{run_id}/status — check scan progress

**Server Startup & Config**
- `scout serve` CLI subcommand (extends existing Click group in scout/cli/bridge.py)
- Runs uvicorn programmatically with --port (default 8000) and --host (default 127.0.0.1) options
- Server and scheduler run as separate processes — SQLite WAL mode handles concurrent access
- CORS allows localhost:5173 (Vite dashboard default)

**Project Structure**
- New package: scout/api/__init__.py (create_app factory, CORS middleware) + scout/api/routes.py (all endpoint handlers)
- Follows existing pattern: scout/cli/, scout/trading/, scout/notifications/

### Claude's Discretion
- Pydantic response model definitions
- SQLAlchemy query patterns for joins (subquery vs eager load)
- Background task implementation (FastAPI BackgroundTasks vs asyncio.create_task)
- Error response format and HTTP status codes for edge cases
- Exact CORS middleware configuration

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope
</user_constraints>

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| API-01 | FastAPI serves GET /api/markets (scanned markets with edge scores) | Subquery join pattern from get_candidates_from_db; Pydantic MarketOut model |
| API-02 | FastAPI serves GET /api/recommendations (active + history) | RecommendationRow + MarketRow join; optional ?status query param |
| API-03 | FastAPI serves GET /api/portfolio (current state + P&L) | PortfolioSnapshotRow + PositionRow + MarketRow inline join |
| API-04 | FastAPI serves GET /api/portfolio/history (time-series for chart) | All PortfolioSnapshotRow ordered by snapshot_at |
| API-05 | FastAPI serves GET /api/performance (win rate, avg edge, ROI, calibration data) | CalibrationTracker.compute_buckets() + aggregation over TradeRow/RecommendationRow |
| API-06 | FastAPI serves POST /api/scan (trigger manual scan) | BackgroundTasks + in-memory state dict; 202 Accepted / 409 Conflict |
</phase_requirements>

---

## Summary

This phase adds a thin FastAPI layer over the existing SQLAlchemy/SQLite stack. The project already has all 8 ORM models, `get_session()`, `run_daily_async()`, and `CalibrationTracker.compute_buckets()` in place — the API phase is almost entirely about wiring them to HTTP endpoints with the right Pydantic response shapes.

The primary technical decisions left to Claude's discretion are: Pydantic v2 response model definitions (using `from_attributes=True` / `model_config = ConfigDict(from_attributes=True)` for ORM compatibility), SQLAlchemy query patterns for the joined endpoints (reuse the existing subquery pattern from `get_candidates_from_db`), and whether to use `FastAPI.BackgroundTasks` or `asyncio.create_task` for the scan trigger. BackgroundTasks is the right call here: it is request-scoped, managed by FastAPI, and the scan pipeline is a single fire-and-forget async call — not a long-running server task.

The critical correctness risk is SQLite concurrent access: the server and scheduler write to the same DB file. SQLite WAL mode is already enabled in Phase 1, so read-heavy API queries can run concurrently with scheduler writes without corruption. The API must never open write sessions except when POST /api/scan fires the pipeline.

**Primary recommendation:** Use `fastapi>=0.115` + `uvicorn>=0.30` (both new additions to pyproject.toml), define Pydantic v2 response models with `from_attributes=True`, reuse the existing subquery join pattern for /api/markets, use `FastAPI.BackgroundTasks` for POST /api/scan, and mount `CORSMiddleware` with `allow_origins=["http://localhost:5173"]`.

---

## Standard Stack

### Core (new additions to pyproject.toml)
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| fastapi | >=0.115,<1.0 | ASGI web framework, routing, validation | Official choice; Pydantic v2 native; auto OpenAPI docs |
| uvicorn | >=0.30 | ASGI server for programmatic startup | FastAPI's standard server; `uvicorn.run()` takes host/port kwargs |

### Already in pyproject.toml (no changes needed)
| Library | Version | Purpose | Notes |
|---------|---------|---------|-------|
| pydantic | >=2.0 | Response model validation/serialization | Use `ConfigDict(from_attributes=True)` for ORM objects |
| sqlalchemy | >=2.0 | DB access via `get_session()` | Existing pattern; all 8 models ready |
| click | >=8.0 | CLI `scout serve` subcommand | Existing bridge.py group |

### No Additional Libraries Needed
- No `python-multipart` (no file uploads)
- No `sqlmodel` (existing ORM models are pure SQLAlchemy — do not migrate)
- No auth library (personal tool, no auth required per REQUIREMENTS.md)
- No Celery/Redis (BackgroundTasks handles single fire-and-forget scan)

**Installation (only new deps):**
```bash
pip install "fastapi>=0.115,<1.0" "uvicorn>=0.30"
# pyproject.toml additions:
#   "fastapi>=0.115,<1.0",
#   "uvicorn>=0.30",
```

---

## Architecture Patterns

### Recommended Project Structure
```
scout/
├── api/
│   ├── __init__.py      # create_app() factory, CORS middleware, app instance
│   └── routes.py        # all endpoint handlers + Pydantic response models
├── cli/
│   └── bridge.py        # add `scout serve` Click command here (existing file)
```

All response model Pydantic classes live in `routes.py` alongside the handlers that use them. This is acceptable for a single-file routes module — no need for a separate `schemas.py` given the scale.

### Pattern 1: create_app Factory
**What:** A function that constructs the FastAPI app with CORS and routes registered; `scout/api/__init__.py` calls it to create a module-level `app` object.
**When to use:** Needed so uvicorn can reference `scout.api:app`, and tests can call `create_app()` independently.
**Example:**
```python
# scout/api/__init__.py
# Source: https://fastapi.tiangolo.com/tutorial/cors/
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from scout.api.routes import router


def create_app() -> FastAPI:
    app = FastAPI(title="Polymarket Scout API")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173"],
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )
    app.include_router(router, prefix="/api")
    return app


app = create_app()
```

### Pattern 2: Pydantic v2 Response Models with ORM Mode
**What:** Pydantic BaseModel subclasses with `model_config = ConfigDict(from_attributes=True)` allow `model_validate(orm_row)` to populate fields from SQLAlchemy ORM attributes directly.
**When to use:** Every endpoint that returns ORM data. Do NOT return raw ORM objects — always serialize through a Pydantic model.
**Example:**
```python
# scout/api/routes.py
# Source: https://docs.pydantic.dev/latest/examples/orms/
from pydantic import BaseModel, ConfigDict

class MarketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    condition_id: str
    question: str
    category: str | None
    volume_24h: float
    liquidity: float
    end_date: datetime
    yes_price: float   # from latest MarketSnapshotRow join
    no_price: float
    edge: float | None  # from latest RecommendationRow join (nullable)
```

Use `model_validate(obj)` for single instances, list comprehensions for collections:
```python
return [MarketOut.model_validate(row) for row in rows]
```

For joined data (market + snapshot), pass a simple dataclass or namedtuple rather than trying to force cross-table ORM objects into a single Pydantic model.

### Pattern 3: Subquery Join for Latest Snapshot (reuse existing pattern)
**What:** Get the latest MarketSnapshotRow per market using a subquery on `MAX(scanned_at)`. This pattern is already established in `get_candidates_from_db` in `scout/cli/bridge.py`.
**When to use:** GET /api/markets endpoint.
**Example:**
```python
# Source: scout/cli/bridge.py (existing pattern — reuse, don't reinvent)
from sqlalchemy import func, select

latest_subq = (
    select(
        MarketSnapshotRow.condition_id,
        func.max(MarketSnapshotRow.scanned_at).label("latest_scanned_at"),
    )
    .group_by(MarketSnapshotRow.condition_id)
    .subquery()
)

rows = (
    session.query(MarketRow, MarketSnapshotRow)
    .join(latest_subq, MarketRow.condition_id == latest_subq.c.condition_id)
    .join(
        MarketSnapshotRow,
        (MarketSnapshotRow.condition_id == latest_subq.c.condition_id)
        & (MarketSnapshotRow.scanned_at == latest_subq.c.latest_scanned_at),
    )
    .filter(MarketRow.active.is_(True))
    .all()
)
```
Build response dicts manually from the `(market, snapshot)` tuples rather than using ORM relationships.

### Pattern 4: BackgroundTasks for POST /api/scan
**What:** FastAPI's `BackgroundTasks` dependency runs the async scan after the 202 response is sent. In-memory dict tracks current/last run state.
**When to use:** POST /api/scan — fire-and-forget pipeline trigger with 409 guard.

```python
# scout/api/routes.py
# Source: https://fastapi.tiangolo.com/tutorial/background-tasks/
import asyncio
import uuid
from fastapi import BackgroundTasks, HTTPException

_scan_state: dict = {"running": False, "run_id": None, "last_run": None}


async def _run_scan_pipeline(run_id: str) -> None:
    from scout.cli.daily import run_daily_async
    try:
        stats = await run_daily_async()
        _scan_state["last_run"] = {"run_id": run_id, "status": "complete", "stats": stats}
    except Exception as exc:
        _scan_state["last_run"] = {"run_id": run_id, "status": "error", "error": str(exc)}
    finally:
        _scan_state["running"] = False
        _scan_state["run_id"] = None


@router.post("/scan", status_code=202)
async def trigger_scan(background_tasks: BackgroundTasks) -> dict:
    if _scan_state["running"]:
        raise HTTPException(status_code=409, detail="Scan already running")
    run_id = str(uuid.uuid4())
    _scan_state["running"] = True
    _scan_state["run_id"] = run_id
    background_tasks.add_task(_run_scan_pipeline, run_id)
    return {"run_id": run_id, "status": "accepted"}
```

**Important:** `BackgroundTasks.add_task()` with an async function works correctly in FastAPI — FastAPI awaits it after the response is sent. Do NOT use `asyncio.create_task()` here; it bypasses FastAPI's task lifecycle management and can cause event loop issues.

### Pattern 5: uvicorn Programmatic Startup via Click
**What:** The `scout serve` CLI command calls `uvicorn.run()` with the app object directly.
**When to use:** Always — matches existing CLI UX (`scout scan`, `scout run-daily`, `scout serve`).

```python
# scout/cli/bridge.py — add to existing cli group
import uvicorn

@cli.command("serve")
@click.option("--host", default="127.0.0.1", show_default=True)
@click.option("--port", default=8000, show_default=True)
def serve(host: str, port: int) -> None:
    """Start the FastAPI API server."""
    setup_logging()
    from scout.api import app
    uvicorn.run(app, host=host, port=port)
```

`uvicorn.run()` accepts the app object directly (not a string import path) when called programmatically. This avoids the `--factory` flag complexity.

### Pattern 6: Session-per-Request via Dependency
**What:** Each route handler gets a fresh SQLAlchemy Session, closed in a `finally` block. Use a simple local variable — no FastAPI `Depends()` generator needed given sync SQLAlchemy.
**When to use:** All read endpoints.

```python
# In each route handler:
def get_markets() -> list[MarketOut]:
    session = get_session()
    try:
        # ... query ...
        return results
    finally:
        session.close()
```

Alternatively, use a FastAPI `Depends` generator for cleaner code:
```python
from collections.abc import Generator
from sqlalchemy.orm import Session
from scout.db.engine import get_session as _get_session

def db_session() -> Generator[Session, None, None]:
    session = _get_session()
    try:
        yield session
    finally:
        session.close()

# In route:
@router.get("/markets")
def get_markets(session: Session = Depends(db_session)) -> list[MarketOut]:
    ...
```

### Anti-Patterns to Avoid

- **Returning SQLAlchemy ORM objects directly:** FastAPI cannot serialize them — always go through Pydantic models.
- **Using `orm_mode = True` (Pydantic v1 syntax):** This project uses pydantic>=2.0; use `model_config = ConfigDict(from_attributes=True)` instead.
- **`asyncio.create_task()` in route handlers:** Tasks created this way are not tied to the request lifecycle and can run after the app shuts down; use `BackgroundTasks` instead.
- **Opening write sessions in GET endpoints:** All GET endpoints are read-only; never call `session.commit()` in a GET handler.
- **Importing `scout.api.app` at module level in bridge.py:** Import inside the `serve` command function body to avoid circular import issues at CLI startup.
- **`@app.on_event("startup")`:** Deprecated in FastAPI; use `lifespan` context manager if startup/shutdown hooks are ever needed (they are not needed in this phase).

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Request/response validation | Custom type-checking decorators | Pydantic v2 BaseModel | Edge cases in type coercion, nested models, error messages |
| CORS headers | Custom middleware | `CORSMiddleware` from `fastapi.middleware.cors` | Pre-flight OPTIONS handling, multiple origins, credentials — 10+ edge cases |
| OpenAPI docs | Manual docs page | FastAPI auto-generates at `/docs` (Swagger) and `/redoc` | Free, always in sync with code |
| Concurrent scan guard | Database locks | In-memory dict with `running: bool` | Per the decision: no DB persistence; simple boolean is sufficient for single-process server |
| JSON serialization of datetime | `str(dt)` workarounds | Pydantic model with `datetime` type fields | Handles TZ-naive SQLite datetimes, ISO 8601 output automatically |

**Key insight:** FastAPI + Pydantic handle the entire request/response lifecycle. The work in this phase is almost entirely query logic and response model field selection — not framework setup.

---

## Common Pitfalls

### Pitfall 1: TZ-Naive Datetimes from SQLite
**What goes wrong:** SQLite stores datetimes without timezone. When Pydantic serializes a `datetime` field, it outputs a naive ISO string without `Z` or `+00:00`. React's `Date.parse()` may misinterpret these.
**Why it happens:** The existing models store `end_date`, `created_at`, etc. as naive UTC (confirmed in `daily.py`: `market.end_date.replace(tzinfo=None)`).
**How to avoid:** In Pydantic response models, use `datetime` type (not `str`). Pydantic v2 will serialize as ISO 8601. Optionally add a `model_serializer` or `field_serializer` to append `Z` suffix, but the React dashboard (Phase 7) can also handle this at the display layer.
**Warning signs:** Dates appear as "1970" or shifted 5+ hours in the dashboard.

### Pitfall 2: BackgroundTasks with asyncio.run() Conflict
**What goes wrong:** `run_daily_async()` is designed to be `await`-ed inside an already-running event loop. The existing CLI wrapper uses `asyncio.run()`. If the route handler or background task calls `asyncio.run()` instead of `await`, it will raise `RuntimeError: This event loop is already running`.
**Why it happens:** FastAPI runs in an async event loop (uvicorn). `asyncio.run()` tries to create a new loop.
**How to avoid:** In the background task function, `await run_daily_async()` directly — never call `asyncio.run(run_daily_async())` inside a FastAPI context.

### Pitfall 3: Pydantic v1 orm_mode Syntax
**What goes wrong:** Using `class Config: orm_mode = True` (Pydantic v1 style) triggers a deprecation warning and may fail in strict mode.
**Why it happens:** Many tutorials still show v1 syntax; the project uses `pydantic>=2.0`.
**How to avoid:** Always use `model_config = ConfigDict(from_attributes=True)`.

### Pitfall 4: Missing Edge Score in /api/markets
**What goes wrong:** `MarketRow` has no `edge` column — edge lives on `RecommendationRow`. The `/api/markets` endpoint must decide: join recommendations or return `null` for markets without an active recommendation.
**Why it happens:** Design decision: markets are scanned independently of analysis; not all markets have recommendations.
**How to avoid:** Left-join `RecommendationRow` on `condition_id` with `status='active'`; if no recommendation exists, `edge=None`. The Pydantic model uses `edge: float | None`.

### Pitfall 5: Thread-Safety of _scan_state Dict
**What goes wrong:** The in-memory `_scan_state` dict is module-level. With uvicorn's default single-worker async mode, concurrent access is safe (single event loop). If multiple uvicorn workers are ever used, the dict becomes per-process and the 409 guard breaks.
**Why it happens:** Assumption of single-worker deployment (correct for a personal tool).
**How to avoid:** Document the single-worker assumption. Do NOT use `uvicorn --workers N` with this implementation. Per CONTEXT.md this is acceptable.

### Pitfall 6: SQLite WAL and Long-Running Readers
**What goes wrong:** SQLite WAL mode allows concurrent reads + one writer, but long-running read transactions can block WAL checkpointing, eventually degrading write performance.
**Why it happens:** If a GET handler holds a session open for seconds (e.g., slow calibration query), it blocks checkpoint.
**How to avoid:** All GET handlers close sessions in `finally` blocks (or use Depends generator). Keep queries fast — no N+1 queries; use the subquery join pattern.

---

## Code Examples

### Full /api/portfolio Response Shape
```python
# scout/api/routes.py
class PositionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    condition_id: str
    question: str          # joined from MarketRow
    side: str
    entry_price: float
    current_price: float
    shares: float
    size_usd: float
    unrealized_pnl: float
    status: str
    opened_at: datetime

class PortfolioOut(BaseModel):
    balance: float
    unrealized_pnl: float
    realized_pnl: float
    roi: float
    win_rate: float
    open_positions: list[PositionOut]

@router.get("/portfolio", response_model=PortfolioOut)
def get_portfolio(session: Session = Depends(db_session)) -> PortfolioOut:
    snapshot = (
        session.query(PortfolioSnapshotRow)
        .order_by(PortfolioSnapshotRow.snapshot_at.desc())
        .first()
    )
    positions = (
        session.query(PositionRow, MarketRow)
        .join(MarketRow, PositionRow.condition_id == MarketRow.condition_id)
        .filter(PositionRow.status == "open")
        .all()
    )
    pos_out = [
        PositionOut(
            id=p.id,
            condition_id=p.condition_id,
            question=m.question,
            side=p.side,
            entry_price=p.entry_price,
            current_price=p.current_price,
            shares=p.shares,
            size_usd=p.size_usd,
            unrealized_pnl=p.unrealized_pnl,
            status=p.status,
            opened_at=p.opened_at,
        )
        for p, m in positions
    ]
    if snapshot is None:
        return PortfolioOut(
            balance=200.0, unrealized_pnl=0.0, realized_pnl=0.0,
            roi=0.0, win_rate=0.0, open_positions=pos_out
        )
    return PortfolioOut(
        balance=snapshot.balance,
        unrealized_pnl=snapshot.unrealized_pnl,
        realized_pnl=snapshot.realized_pnl,
        roi=snapshot.roi,
        win_rate=snapshot.win_rate,
        open_positions=pos_out,
    )
```

### /api/performance Response Shape
```python
class CalibrationBucketOut(BaseModel):
    label: str
    count: int
    avg_predicted: float
    avg_actual: float
    calibration_error: float

class PerformanceOut(BaseModel):
    win_rate: float
    avg_edge: float
    roi: float
    total_trades: int
    calibration_buckets: list[CalibrationBucketOut]

@router.get("/performance", response_model=PerformanceOut)
def get_performance(session: Session = Depends(db_session)) -> PerformanceOut:
    from scout.trading.calibration import CalibrationTracker
    snapshot = (
        session.query(PortfolioSnapshotRow)
        .order_by(PortfolioSnapshotRow.snapshot_at.desc())
        .first()
    )
    total_trades = session.query(TradeRow).count()
    avg_edge_row = session.query(func.avg(RecommendationRow.edge)).scalar()
    tracker = CalibrationTracker(session)
    buckets = tracker.compute_buckets()
    return PerformanceOut(
        win_rate=snapshot.win_rate if snapshot else 0.0,
        avg_edge=float(avg_edge_row or 0.0),
        roi=snapshot.roi if snapshot else 0.0,
        total_trades=total_trades,
        calibration_buckets=[
            CalibrationBucketOut(
                label=b.label, count=b.count,
                avg_predicted=b.avg_predicted, avg_actual=b.avg_actual,
                calibration_error=b.calibration_error,
            )
            for b in buckets
        ],
    )
```

### /api/scan/{run_id}/status
```python
@router.get("/scan/{run_id}/status")
def get_scan_status(run_id: str) -> dict:
    if _scan_state["run_id"] == run_id and _scan_state["running"]:
        return {"run_id": run_id, "status": "running"}
    last = _scan_state.get("last_run")
    if last and last["run_id"] == run_id:
        return last
    raise HTTPException(status_code=404, detail="run_id not found")
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `class Config: orm_mode = True` | `model_config = ConfigDict(from_attributes=True)` | Pydantic v2 (2023) | Must use v2 syntax; v1 syntax raises deprecation |
| `@app.on_event("startup")` | `@asynccontextmanager` lifespan | FastAPI 0.95+ (2023) | on_event deprecated; not needed for this phase |
| `response_model=` kwarg for serialization | Same — still current | N/A | Still the correct pattern |
| `model_validate_from_orm()` | `model_validate(obj)` | Pydantic v2 | model_validate works for both dict and ORM objects with from_attributes=True |

**Deprecated/outdated:**
- `orm_mode = True` in `class Config`: replaced by `ConfigDict(from_attributes=True)`
- `@app.on_event`: replaced by lifespan (not needed here)
- `uvicorn.run("module:app", ...)` string path: still works but direct object reference is cleaner for programmatic use

---

## Open Questions

1. **Edge score in /api/markets: join RecommendationRow or omit?**
   - What we know: MarketRow has no edge column; edge is on RecommendationRow with status='active'
   - What's unclear: Should markets with no active recommendation show edge=null or be excluded?
   - Recommendation: Include all active markets, left-join recommendations, edge=null for unanalyzed markets. This matches "all scanned markets" in API-01.

2. **Whale endpoint time window for "recent"**
   - What we know: WhaleTradeRow has `detected_at`; no recency filter was specified in CONTEXT.md
   - What's unclear: How many rows does "recent" mean for the whale panel?
   - Recommendation: Return all rows ordered by `detected_at DESC`, limit 100. Dashboard can further filter. Add `?limit=N` optional query param.

3. **/api/recommendations ?status filter: active only or all?**
   - What we know: CONTEXT.md says "all recommendations; optional ?status=active filter"
   - What's unclear: Default behavior when no filter — return all statuses including closed/expired?
   - Recommendation: Default to all statuses ordered by `created_at DESC`. The `?status=active` filter is additive. This maximizes dashboard utility.

---

## Sources

### Primary (HIGH confidence)
- FastAPI official docs — CORS: https://fastapi.tiangolo.com/tutorial/cors/
- FastAPI official docs — Background Tasks: https://fastapi.tiangolo.com/tutorial/background-tasks/
- Pydantic v2 official docs — ORM mode: https://docs.pydantic.dev/latest/examples/orms/
- `scout/cli/bridge.py` — subquery join pattern (existing codebase, verified by direct read)
- `scout/db/models.py` — all 8 ORM model schemas (verified by direct read)
- `scout/cli/daily.py` — `run_daily_async()` signature and behavior (verified by direct read)
- `scout/trading/calibration.py` — `CalibrationTracker.compute_buckets()` return type (verified by direct read)

### Secondary (MEDIUM confidence)
- FastAPI latest version 0.135.x (2026): https://pypi.org/project/fastapi/
- Uvicorn latest 0.30+: https://uvicorn.dev/
- Pydantic v2 + SQLAlchemy ORM pattern overview: https://medium.com/@tclaitken/setting-up-a-fastapi-app-with-async-sqlalchemy-2-0-pydantic-v2-e6c540be4308

### Tertiary (LOW confidence)
- None — all critical claims verified via official docs or direct codebase read.

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — FastAPI/uvicorn are the locked choice; versions verified via PyPI
- Architecture patterns: HIGH — Pydantic v2 from_attributes, CORS middleware, BackgroundTasks all verified against official FastAPI/Pydantic docs
- SQLAlchemy query patterns: HIGH — subquery join pattern copied directly from existing `get_candidates_from_db` in bridge.py
- Pitfalls: HIGH — TZ-naive issue and asyncio.run conflict verified against codebase; Pydantic v1/v2 syntax verified against docs

**Research date:** 2026-03-29
**Valid until:** 2026-06-29 (FastAPI/Pydantic are stable; 90-day validity reasonable)
