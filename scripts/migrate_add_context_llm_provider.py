#!/usr/bin/env python3
"""Idempotent migration: add context_llm_provider column to paper_trade_logs.

Run: uv run python scripts/migrate_add_context_llm_provider.py
Safe to run multiple times — duplicate column error is silently caught.
"""
import pathlib
import sqlite3
import sys

DB_PATH = pathlib.Path("data/scout.db")


def main() -> None:
    if not DB_PATH.exists():
        print(f"Database not found at {DB_PATH} — skipping migration")
        sys.exit(0)

    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute(
            "ALTER TABLE paper_trade_logs ADD COLUMN context_llm_provider TEXT"
        )
        conn.commit()
        print("Migration applied: context_llm_provider column added to paper_trade_logs")
    except sqlite3.OperationalError as exc:
        if "duplicate column name" in str(exc).lower():
            print("Migration already applied (idempotent) — skipping")
        else:
            raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
