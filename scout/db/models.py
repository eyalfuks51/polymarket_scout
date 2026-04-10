"""SQLAlchemy ORM models for all domain tables."""

from __future__ import annotations

import datetime

from sqlalchemy import DateTime, Float, Integer, String, Text, Boolean, ForeignKey
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def _utcnow() -> datetime.datetime:
    """Return current UTC datetime."""
    return datetime.datetime.now(datetime.timezone.utc)


class Base(DeclarativeBase):
    """Base class for all ORM models."""


class MarketRow(Base):
    """Polymarket market, keyed by condition_id."""

    __tablename__ = "markets"

    condition_id: Mapped[str] = mapped_column(String, primary_key=True)
    question: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str | None] = mapped_column(String, nullable=True)
    slug: Mapped[str | None] = mapped_column(String, nullable=True)
    volume_24h: Mapped[float] = mapped_column(Float, nullable=False)
    liquidity: Mapped[float] = mapped_column(Float, nullable=False)
    end_date: Mapped[datetime.datetime] = mapped_column(DateTime, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_scanned_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False, default=_utcnow
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=True, default=_utcnow, onupdate=_utcnow
    )


class MarketSnapshotRow(Base):
    """Point-in-time price/volume snapshot for a market."""

    __tablename__ = "market_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    condition_id: Mapped[str] = mapped_column(
        String, ForeignKey("markets.condition_id"), nullable=False
    )
    yes_price: Mapped[float] = mapped_column(Float, nullable=False)
    no_price: Mapped[float] = mapped_column(Float, nullable=False)
    volume_24h: Mapped[float] = mapped_column(Float, nullable=False)
    liquidity: Mapped[float] = mapped_column(Float, nullable=False)
    scanned_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False, default=_utcnow
    )


class RecommendationRow(Base):
    """AI-generated trading recommendation."""

    __tablename__ = "recommendations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    condition_id: Mapped[str] = mapped_column(
        String, ForeignKey("markets.condition_id"), nullable=False
    )
    side: Mapped[str] = mapped_column(String, nullable=False)
    ai_probability: Mapped[float] = mapped_column(Float, nullable=False)
    market_price: Mapped[float] = mapped_column(Float, nullable=False)
    edge: Mapped[float] = mapped_column(Float, nullable=False)
    confidence: Mapped[str] = mapped_column(String, nullable=False)
    reasoning: Mapped[str] = mapped_column(Text, nullable=False)
    composite_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String, nullable=False, default="active")
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False, default=_utcnow
    )


class TradeRow(Base):
    """Executed (or paper) trade record."""

    __tablename__ = "trades"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    condition_id: Mapped[str] = mapped_column(
        String, ForeignKey("markets.condition_id"), nullable=False
    )
    recommendation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("recommendations.id"), nullable=False
    )
    side: Mapped[str] = mapped_column(String, nullable=False)
    entry_price: Mapped[float] = mapped_column(Float, nullable=False)
    size_usd: Mapped[float] = mapped_column(Float, nullable=False)
    shares: Mapped[float] = mapped_column(Float, nullable=False)
    slippage: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False, default=_utcnow
    )


class PositionRow(Base):
    """Open or closed position tied to a trade."""

    __tablename__ = "positions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    condition_id: Mapped[str] = mapped_column(
        String, ForeignKey("markets.condition_id"), nullable=False
    )
    trade_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("trades.id"), nullable=False
    )
    side: Mapped[str] = mapped_column(String, nullable=False)
    entry_price: Mapped[float] = mapped_column(Float, nullable=False)
    current_price: Mapped[float] = mapped_column(Float, nullable=False)
    shares: Mapped[float] = mapped_column(Float, nullable=False)
    size_usd: Mapped[float] = mapped_column(Float, nullable=False)
    unrealized_pnl: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, default="open")
    opened_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False, default=_utcnow
    )
    closed_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime, nullable=True
    )


class PortfolioSnapshotRow(Base):
    """Periodic portfolio health snapshot."""

    __tablename__ = "portfolio_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    balance: Mapped[float] = mapped_column(Float, nullable=False)
    unrealized_pnl: Mapped[float] = mapped_column(Float, nullable=False)
    realized_pnl: Mapped[float] = mapped_column(Float, nullable=False)
    roi: Mapped[float] = mapped_column(Float, nullable=False)
    win_rate: Mapped[float] = mapped_column(Float, nullable=False)
    open_positions: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False, default=_utcnow
    )


class CalibrationLogRow(Base):
    """Track AI prediction accuracy against actual outcomes."""

    __tablename__ = "calibration_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    condition_id: Mapped[str] = mapped_column(
        String, ForeignKey("markets.condition_id"), nullable=False
    )
    ai_probability: Mapped[float] = mapped_column(Float, nullable=False)
    market_price_at_prediction: Mapped[float] = mapped_column(Float, nullable=False)
    actual_outcome: Mapped[float | None] = mapped_column(Float, nullable=True)
    resolved_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime, nullable=True
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False, default=_utcnow
    )


class WhaleTradeRow(Base):
    """Large trade detected via CLOB API."""

    __tablename__ = "whale_trades"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    condition_id: Mapped[str] = mapped_column(
        String, ForeignKey("markets.condition_id"), nullable=False
    )
    token_id: Mapped[str] = mapped_column(String, nullable=False)
    side: Mapped[str] = mapped_column(String, nullable=False)
    size_usd: Mapped[float] = mapped_column(Float, nullable=False)
    price: Mapped[float] = mapped_column(Float, nullable=False)
    detected_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False, default=_utcnow
    )


class PaperTradeLogRow(Base):
    """Paper trade log for v2.0 BUY signals — tracks hypothetical trades for system evaluation."""

    __tablename__ = "paper_trade_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    condition_id: Mapped[str] = mapped_column(String, nullable=False)
    market_question: Mapped[str] = mapped_column(String, nullable=False)
    side: Mapped[str] = mapped_column(String, nullable=False)  # "YES" or "NO"
    market_price_at_signal: Mapped[float] = mapped_column(Float, nullable=False)
    fair_value_phase1: Mapped[float] = mapped_column(Float, nullable=False)
    calibrated_prob_phase2: Mapped[float] = mapped_column(Float, nullable=False)
    confidence: Mapped[str] = mapped_column(String, nullable=False)  # "HIGH", "MEDIUM", "LOW"
    recommendation: Mapped[str] = mapped_column(String, nullable=False)  # "BUY_YES" or "BUY_NO"
    edge: Mapped[float] = mapped_column(Float, nullable=False)
    quarter_kelly_stake: Mapped[float] = mapped_column(Float, nullable=False)
    domain_label: Mapped[str] = mapped_column(String, nullable=False, default="General")
    resolution_date: Mapped[datetime.datetime | None] = mapped_column(DateTime, nullable=True)
    actual_outcome: Mapped[str | None] = mapped_column(String, nullable=True)
    pnl: Mapped[float | None] = mapped_column(Float, nullable=True)
    logged_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False, default=_utcnow
    )
    resolved_at: Mapped[datetime.datetime | None] = mapped_column(DateTime, nullable=True)
    current_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    unrealized_pnl: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Early-exit columns (nullable for backwards compatibility with existing rows)
    early_exit: Mapped[bool | None] = mapped_column(Boolean, nullable=True, default=None)
    exit_reason: Mapped[str | None] = mapped_column(String, nullable=True, default=None)
    exit_price: Mapped[float | None] = mapped_column(Float, nullable=True, default=None)
    context_llm_provider: Mapped[str | None] = mapped_column(String, nullable=True, default=None)


class PositionReevalRow(Base):
    """Re-evaluation result for an open position against fresh news."""

    __tablename__ = "position_reevals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    condition_id: Mapped[str] = mapped_column(
        String, ForeignKey("markets.condition_id"), nullable=False
    )
    original_probability: Mapped[float] = mapped_column(Float, nullable=False)
    new_probability: Mapped[float] = mapped_column(Float, nullable=False)
    probability_shift: Mapped[float] = mapped_column(Float, nullable=False)
    reasoning: Mapped[str] = mapped_column(Text, nullable=False)
    news_summary: Mapped[str] = mapped_column(Text, nullable=False)
    material_change: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False, default=_utcnow
    )


class TokenUsageLogRow(Base):
    """Per-agent token usage log for each SCOUT pipeline run."""

    __tablename__ = "token_usage_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(String, nullable=False)
    pipeline: Mapped[str] = mapped_column(String, nullable=False)  # "v1" or "v2"
    agent: Mapped[str] = mapped_column(String, nullable=False)  # "bear", "bull", "calibrator", "tier1", "tier2"
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    markets_analyzed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    logged_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False, default=_utcnow
    )
