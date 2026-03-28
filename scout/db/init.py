"""Database initialization entry point.

Can be run as: python -m scout.db.init
Or imported: from scout.db.init import main
"""

from __future__ import annotations

import logging

from scout.db.engine import get_engine, init_db

logger = logging.getLogger(__name__)


def main() -> None:
    """Initialize the database: create engine and all tables."""
    engine = get_engine()
    init_db(engine)
    print("Database initialized successfully.")
    logger.info("Database initialization complete.")


if __name__ == "__main__":
    main()
