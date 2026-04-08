"""Database engine factory with WAL mode and session management."""

from __future__ import annotations

import logging
from pathlib import Path

from sqlalchemy import Engine, create_engine, event, inspect as sa_inspect, text
from sqlalchemy.orm import Session, sessionmaker

from scout.config import get_settings
from scout.db.models import Base

logger = logging.getLogger(__name__)

# Guard: track whether migrations have already been applied in this process
_migrations_applied: bool = False


def _set_sqlite_pragmas(dbapi_conn, connection_record) -> None:  # noqa: ANN001
    """Set WAL mode and busy timeout on every new SQLite connection."""
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA busy_timeout=30000")
    cursor.close()


def get_engine(db_url: str | None = None) -> Engine:
    """Create a SQLAlchemy engine with WAL mode and 30s busy timeout.

    Args:
        db_url: SQLite connection string. Defaults to Settings.database_url.

    Returns:
        Configured SQLAlchemy Engine.
    """
    if db_url is None:
        db_url = get_settings().database_url

    # Auto-create the data directory for file-based SQLite databases
    if db_url.startswith("sqlite:///") and db_url != "sqlite:///:memory:":
        db_path = Path(db_url.replace("sqlite:///", ""))
        db_path.parent.mkdir(parents=True, exist_ok=True)

    engine = create_engine(db_url)

    # Register pragma listener for file-based SQLite (not in-memory)
    if db_url.startswith("sqlite"):
        event.listen(engine, "connect", _set_sqlite_pragmas)

    logger.info("Database engine created: %s", db_url)
    return engine


def _migrate_paper_trade_logs(conn) -> None:  # noqa: ANN001
    """Add domain_label column to paper_trade_logs if it doesn't exist yet.

    SQLAlchemy create_all is additive for new tables but does NOT add new columns
    to existing tables. This migration handles existing databases created before
    domain_label was introduced.
    """
    inspector = sa_inspect(conn)
    cols = [c["name"] for c in inspector.get_columns("paper_trade_logs")]
    if "domain_label" not in cols:
        conn.execute(
            text(
                "ALTER TABLE paper_trade_logs ADD COLUMN domain_label TEXT NOT NULL DEFAULT 'General'"
            )
        )
        logger.info("Migrated paper_trade_logs: added domain_label column")


def _migrate_paper_trade_logs_mtm(conn) -> None:  # noqa: ANN001
    """Add current_price and unrealized_pnl columns to paper_trade_logs if missing.

    These columns support mark-to-market (MTM) price tracking for open trades.
    SQLAlchemy create_all does not add columns to existing tables, so this
    migration handles databases created before MTM support was introduced.
    """
    inspector = sa_inspect(conn)
    cols = [c["name"] for c in inspector.get_columns("paper_trade_logs")]
    if "current_price" not in cols:
        conn.execute(text("ALTER TABLE paper_trade_logs ADD COLUMN current_price REAL"))
        logger.info("Migrated paper_trade_logs: added current_price column")
    if "unrealized_pnl" not in cols:
        conn.execute(text("ALTER TABLE paper_trade_logs ADD COLUMN unrealized_pnl REAL"))
        logger.info("Migrated paper_trade_logs: added unrealized_pnl column")


def _migrate_paper_trade_logs_early_exit(conn) -> None:  # noqa: ANN001
    """Add early_exit, exit_reason, exit_price columns to paper_trade_logs if missing.

    These columns support news-driven early-exit tracking introduced in Phase 31.
    SQLAlchemy create_all does not add columns to existing tables, so this
    migration handles databases created before early-exit support was introduced.
    """
    inspector = sa_inspect(conn)
    cols = [c["name"] for c in inspector.get_columns("paper_trade_logs")]
    if "early_exit" not in cols:
        conn.execute(text("ALTER TABLE paper_trade_logs ADD COLUMN early_exit BOOLEAN"))
        logger.info("Migrated paper_trade_logs: added early_exit column")
    if "exit_reason" not in cols:
        conn.execute(text("ALTER TABLE paper_trade_logs ADD COLUMN exit_reason VARCHAR"))
        logger.info("Migrated paper_trade_logs: added exit_reason column")
    if "exit_price" not in cols:
        conn.execute(text("ALTER TABLE paper_trade_logs ADD COLUMN exit_price REAL"))
        logger.info("Migrated paper_trade_logs: added exit_price column")


def _run_migrations(engine: Engine) -> None:
    """Run all additive migrations once per process lifetime.

    Uses a module-level guard so migrations are only checked once regardless of
    how many sessions are created.
    """
    global _migrations_applied  # noqa: PLW0603
    if _migrations_applied:
        return
    with engine.connect() as conn:
        _migrate_paper_trade_logs(conn)
        _migrate_paper_trade_logs_mtm(conn)
        _migrate_paper_trade_logs_early_exit(conn)
        conn.commit()
    _migrations_applied = True


def get_session(engine: Engine | None = None) -> Session:
    """Return a new SQLAlchemy Session bound to the engine.

    Runs create_all and additive column migrations (once per process) so existing
    databases are always up to date before any query is issued.

    Args:
        engine: Optional engine; creates default engine if not provided.

    Returns:
        A new Session instance.
    """
    if engine is None:
        engine = get_engine()
    Base.metadata.create_all(engine)
    _run_migrations(engine)
    factory = sessionmaker(bind=engine)
    return factory()


def init_db(engine: Engine | None = None) -> None:
    """Create all tables defined in the ORM models.

    Args:
        engine: Optional engine; creates default engine if not provided.
    """
    if engine is None:
        engine = get_engine()
    Base.metadata.create_all(engine)
    # Run additive migration for existing databases
    with engine.connect() as conn:
        _migrate_paper_trade_logs(conn)
        conn.commit()
    logger.info("All database tables created successfully.")
