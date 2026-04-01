"""FastAPI route handlers and Pydantic response models for all GET endpoints."""

from __future__ import annotations

import datetime
import uuid
from collections.abc import Generator

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from scout.db.engine import get_session
from scout.db.models import (
    MarketRow,
    MarketSnapshotRow,
    PortfolioSnapshotRow,
    PositionRow,
    RecommendationRow,
    TradeRow,
    WhaleTradeRow,
)
from scout.trading.calibration import CalibrationTracker

router = APIRouter()

# ---------------------------------------------------------------------------
# Scan state: shared in-process state for concurrent scan guard
# ---------------------------------------------------------------------------

_scan_state: dict = {
    "running": False,
    "run_id": None,
    "last_run": None,
}


# ---------------------------------------------------------------------------
# Session dependency
# ---------------------------------------------------------------------------


def db_session() -> Generator[Session, None, None]:
    """Yield a SQLAlchemy session and ensure it is closed on exit."""
    session = get_session()
    try:
        yield session
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Background scan pipeline
# ---------------------------------------------------------------------------


async def _run_scan_pipeline(run_id: str) -> None:
    """Run the full daily pipeline in the background.

    Deferred import of run_daily_async to avoid circular imports at module load.
    Updates _scan_state on completion or error.
    """
    from scout.cli.daily import run_daily_async  # noqa: PLC0415

    try:
        stats = await run_daily_async()
        _scan_state["last_run"] = {"run_id": run_id, "status": "complete", "stats": stats}
    except Exception as exc:  # noqa: BLE001
        _scan_state["last_run"] = {
            "run_id": run_id,
            "status": "error",
            "error": str(exc),
        }
    finally:
        _scan_state["running"] = False
        _scan_state["run_id"] = None


# ---------------------------------------------------------------------------
# Endpoint: POST /scan
# ---------------------------------------------------------------------------


@router.post("/scan", status_code=202)
async def post_scan(background_tasks: BackgroundTasks) -> dict:
    """Trigger a background scan pipeline run.

    Returns 202 with run_id when accepted, or 409 if a scan is already running.
    """
    if _scan_state["running"]:
        raise HTTPException(status_code=409, detail="Scan already running")

    run_id = str(uuid.uuid4())
    _scan_state["running"] = True
    _scan_state["run_id"] = run_id
    background_tasks.add_task(_run_scan_pipeline, run_id)
    return {"run_id": run_id, "status": "accepted"}


# ---------------------------------------------------------------------------
# Endpoint: GET /scan/{run_id}/status
# ---------------------------------------------------------------------------


@router.get("/scan/{run_id}/status")
def get_scan_status(run_id: str) -> dict:
    """Return current status for a scan run.

    Returns running if scan is in progress, complete/error from last_run,
    or 404 if the run_id is unknown.
    """
    if _scan_state["run_id"] == run_id and _scan_state["running"]:
        return {"run_id": run_id, "status": "running"}

    last_run = _scan_state.get("last_run")
    if last_run is not None and last_run.get("run_id") == run_id:
        return {"run_id": run_id, "status": last_run["status"]}

    raise HTTPException(status_code=404, detail="run_id not found")


# ---------------------------------------------------------------------------
# Pydantic response models
# ---------------------------------------------------------------------------


class MarketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    condition_id: str
    question: str
    category: str | None
    volume_24h: float
    liquidity: float
    end_date: datetime.datetime
    yes_price: float
    no_price: float
    edge: float | None


class RecommendationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    condition_id: str
    question: str
    side: str
    ai_probability: float
    market_price: float
    edge: float
    confidence: str
    reasoning: str
    composite_score: float | None
    status: str
    created_at: datetime.datetime


class PositionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    condition_id: str
    question: str
    side: str
    entry_price: float
    current_price: float
    shares: float
    size_usd: float
    unrealized_pnl: float
    status: str
    opened_at: datetime.datetime


class PortfolioOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    balance: float
    total_value: float
    unrealized_pnl: float
    realized_pnl: float
    roi: float
    win_rate: float
    open_positions: list[PositionOut]


class SnapshotOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    balance: float
    unrealized_pnl: float
    realized_pnl: float
    roi: float
    win_rate: float
    open_positions: int
    snapshot_at: datetime.datetime


class CalibrationBucketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    label: str
    count: int
    avg_predicted: float
    avg_actual: float
    calibration_error: float


class PerformanceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    win_rate: float
    avg_edge: float
    roi: float
    total_trades: int
    calibration_buckets: list[CalibrationBucketOut]


class BrierScoreOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    category: str
    score: float
    count: int
    sufficient: bool
    avg_predicted: float
    avg_actual: float
    bias: float


class CalibrationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    total_resolved: int
    sufficient_for_tuning: bool
    brier_scores: list[BrierScoreOut]
    buckets: list[CalibrationBucketOut]


class WhaleTradeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    condition_id: str
    question: str
    token_id: str
    side: str
    size_usd: float
    price: float
    detected_at: datetime.datetime


# ---------------------------------------------------------------------------
# Endpoint: GET /markets
# ---------------------------------------------------------------------------


@router.get("/markets", response_model=list[MarketOut])
def get_markets(session: Session = Depends(db_session)) -> list[MarketOut]:
    """Return all active markets with latest snapshot prices and optional edge."""
    # Build subquery: latest scanned_at per market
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

    # Build edge lookup from active recommendations
    active_recs = (
        session.query(RecommendationRow)
        .filter(RecommendationRow.status == "active")
        .all()
    )
    edge_by_market: dict[str, float] = {r.condition_id: r.edge for r in active_recs}

    result = []
    for market, snapshot in rows:
        result.append(
            MarketOut(
                condition_id=market.condition_id,
                question=market.question,
                category=market.category,
                volume_24h=market.volume_24h,
                liquidity=market.liquidity,
                end_date=market.end_date,
                yes_price=snapshot.yes_price,
                no_price=snapshot.no_price,
                edge=edge_by_market.get(market.condition_id),
            )
        )
    return result


# ---------------------------------------------------------------------------
# Endpoint: GET /recommendations
# ---------------------------------------------------------------------------


@router.get("/recommendations", response_model=list[RecommendationOut])
def get_recommendations(
    status: str | None = Query(default=None),
    session: Session = Depends(db_session),
) -> list[RecommendationOut]:
    """Return recommendations joined with market question; optional ?status filter."""
    query = session.query(RecommendationRow, MarketRow).join(
        MarketRow, RecommendationRow.condition_id == MarketRow.condition_id
    )
    if status is not None:
        query = query.filter(RecommendationRow.status == status)
    rows = query.order_by(RecommendationRow.created_at.desc()).all()

    result = []
    for rec, market in rows:
        result.append(
            RecommendationOut(
                id=rec.id,
                condition_id=rec.condition_id,
                question=market.question,
                side=rec.side,
                ai_probability=rec.ai_probability,
                market_price=rec.market_price,
                edge=rec.edge,
                confidence=rec.confidence,
                reasoning=rec.reasoning,
                composite_score=rec.composite_score,
                status=rec.status,
                created_at=rec.created_at,
            )
        )
    return result


# ---------------------------------------------------------------------------
# Endpoint: GET /portfolio
# ---------------------------------------------------------------------------


@router.get("/portfolio", response_model=PortfolioOut)
def get_portfolio(session: Session = Depends(db_session)) -> PortfolioOut:
    """Return latest portfolio snapshot with inline open positions."""
    snapshot = (
        session.query(PortfolioSnapshotRow)
        .order_by(PortfolioSnapshotRow.snapshot_at.desc())
        .first()
    )

    # Fetch open positions joined with market question
    position_rows = (
        session.query(PositionRow, MarketRow)
        .join(MarketRow, PositionRow.condition_id == MarketRow.condition_id)
        .filter(PositionRow.status == "open")
        .all()
    )

    open_positions = [
        PositionOut(
            id=pos.id,
            condition_id=pos.condition_id,
            question=market.question,
            side=pos.side,
            entry_price=pos.entry_price,
            current_price=pos.current_price,
            shares=pos.shares,
            size_usd=pos.size_usd,
            unrealized_pnl=pos.unrealized_pnl,
            status=pos.status,
            opened_at=pos.opened_at,
        )
        for pos, market in position_rows
    ]

    if snapshot is None:
        return PortfolioOut(
            balance=200.0,
            total_value=200.0,
            unrealized_pnl=0.0,
            realized_pnl=0.0,
            roi=0.0,
            win_rate=0.0,
            open_positions=[],
        )

    # Total portfolio value = cash balance + current value of all open positions
    position_value = sum(p.size_usd + p.unrealized_pnl for p in open_positions)
    total_value = snapshot.balance + position_value

    return PortfolioOut(
        balance=snapshot.balance,
        total_value=total_value,
        unrealized_pnl=snapshot.unrealized_pnl,
        realized_pnl=snapshot.realized_pnl,
        roi=snapshot.roi,
        win_rate=snapshot.win_rate,
        open_positions=open_positions,
    )


# ---------------------------------------------------------------------------
# Endpoint: GET /portfolio/history
# ---------------------------------------------------------------------------


@router.get("/portfolio/history", response_model=list[SnapshotOut])
def get_portfolio_history(session: Session = Depends(db_session)) -> list[SnapshotOut]:
    """Return all portfolio snapshots ordered by snapshot_at ascending."""
    rows = (
        session.query(PortfolioSnapshotRow)
        .order_by(PortfolioSnapshotRow.snapshot_at.asc())
        .all()
    )
    return [SnapshotOut.model_validate(row) for row in rows]


# ---------------------------------------------------------------------------
# Endpoint: GET /performance
# ---------------------------------------------------------------------------


@router.get("/performance", response_model=PerformanceOut)
def get_performance(session: Session = Depends(db_session)) -> PerformanceOut:
    """Return aggregated performance stats and calibration buckets."""
    latest_snapshot = (
        session.query(PortfolioSnapshotRow)
        .order_by(PortfolioSnapshotRow.snapshot_at.desc())
        .first()
    )

    win_rate = latest_snapshot.win_rate if latest_snapshot else 0.0
    roi = latest_snapshot.roi if latest_snapshot else 0.0

    total_trades = session.query(func.count(TradeRow.id)).scalar() or 0

    avg_edge_result = session.query(func.avg(RecommendationRow.edge)).scalar()
    avg_edge = float(avg_edge_result) if avg_edge_result is not None else 0.0

    calibration_buckets_raw = CalibrationTracker(session).compute_buckets()
    calibration_buckets = [
        CalibrationBucketOut(
            label=b.label,
            count=b.count,
            avg_predicted=b.avg_predicted,
            avg_actual=b.avg_actual,
            calibration_error=b.calibration_error,
        )
        for b in calibration_buckets_raw
    ]

    return PerformanceOut(
        win_rate=win_rate,
        avg_edge=avg_edge,
        roi=roi,
        total_trades=total_trades,
        calibration_buckets=calibration_buckets,
    )


# ---------------------------------------------------------------------------
# Endpoint: GET /calibration
# ---------------------------------------------------------------------------


@router.get("/calibration", response_model=CalibrationOut)
def get_calibration(session: Session = Depends(db_session)) -> CalibrationOut:
    """Return Brier scores by category and calibration buckets."""
    tracker = CalibrationTracker(session)
    data = tracker.export_calibration_data()
    return CalibrationOut(
        total_resolved=data["total_resolved"],
        sufficient_for_tuning=data["sufficient_for_tuning"],
        brier_scores=[BrierScoreOut(**b) for b in data["brier_scores"]],
        buckets=[CalibrationBucketOut(**b) for b in data["buckets"]],
    )


# ---------------------------------------------------------------------------
# Endpoint: GET /whales
# ---------------------------------------------------------------------------


@router.get("/whales", response_model=list[WhaleTradeOut])
def get_whales(session: Session = Depends(db_session)) -> list[WhaleTradeOut]:
    """Return recent whale trades joined with market question, limit 100."""
    rows = (
        session.query(WhaleTradeRow, MarketRow)
        .join(MarketRow, WhaleTradeRow.condition_id == MarketRow.condition_id)
        .order_by(WhaleTradeRow.detected_at.desc())
        .limit(100)
        .all()
    )

    return [
        WhaleTradeOut(
            id=whale.id,
            condition_id=whale.condition_id,
            question=market.question,
            token_id=whale.token_id,
            side=whale.side,
            size_usd=whale.size_usd,
            price=whale.price,
            detected_at=whale.detected_at,
        )
        for whale, market in rows
    ]
