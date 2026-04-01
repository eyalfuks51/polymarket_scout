"""Database engine factory with WAL mode and session management."""

from __future__ import annotations

import logging
from pathlib import Path

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from scout.config import get_settings
from scout.db.models import Base

logger = logging.getLogger(__name__)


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


def get_session(engine: Engine | None = None) -> Session:
    """Return a new SQLAlchemy Session bound to the engine.

    Args:
        engine: Optional engine; creates default engine if not provided.

    Returns:
        A new Session instance.
    """
    if engine is None:
        engine = get_engine()
    Base.metadata.create_all(engine)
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
    logger.info("All database tables created successfully.")
