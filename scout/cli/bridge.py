"""CLI bridge: export-candidates and import-recommendations commands.

Module-level helper functions are defined first so pipeline.py can import
them directly without needing a Click context.
"""

from __future__ import annotations

import datetime
import json
import logging
import sys

import click
from sqlalchemy.orm import Session

from scout.db.engine import get_session
from scout.db.models import MarketRow, MarketSnapshotRow, RecommendationRow

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Module-level helper functions (importable by pipeline.py and others)
# ---------------------------------------------------------------------------


def get_candidates_from_db(
    session: Session,
    limit: int = 50,
    binary_only: bool = True,
) -> list[dict]:
    """Query active markets with their latest snapshot.

    Args:
        session: SQLAlchemy Session to use for queries.
        limit: Maximum number of markets to return.
        binary_only: If True, only include markets with exactly 2 outcomes
            (binary markets). Currently a placeholder — token filtering
            is deferred to Phase 3 when token data is available.

    Returns:
        List of dicts with condition_id, question, description,
        hours_to_expiry, category, slug, yes_price, no_price,
        volume_24h, liquidity.
    """
    now = datetime.datetime.now(datetime.UTC)

    # Subquery: latest scanned_at per condition_id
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
        .join(
            latest_subq,
            MarketRow.condition_id == latest_subq.c.condition_id,
        )
        .join(
            MarketSnapshotRow,
            (MarketSnapshotRow.condition_id == latest_subq.c.condition_id)
            & (MarketSnapshotRow.scanned_at == latest_subq.c.latest_scanned_at),
        )
        .filter(MarketRow.active.is_(True))
        .limit(limit)
        .all()
    )

    candidates = []
    for market, snapshot in rows:
        # Compute hours to expiry; handle naive datetimes from SQLite
        end_date = market.end_date
        if end_date.tzinfo is None:
            end_date = end_date.replace(tzinfo=datetime.UTC)
        delta = end_date - now
        hours_to_expiry = delta.total_seconds() / 3600.0

        candidates.append(
            {
                "condition_id": market.condition_id,
                "question": market.question,
                "description": market.description,
                "hours_to_expiry": hours_to_expiry,
                "category": market.category,
                "slug": market.slug,
                "yes_price": snapshot.yes_price,
                "no_price": snapshot.no_price,
                "volume_24h": snapshot.volume_24h,
                "liquidity": snapshot.liquidity,
            }
        )

    return candidates


def upsert_recommendations(session: Session, recommendations: list[dict]) -> int:
    """Upsert AI-generated recommendations into the DB.

    For each recommendation dict:
    - Validates required fields are present.
    - Skips LOW confidence records (AI-04).
    - If an active RecommendationRow exists for the same condition_id,
      updates it in place (no duplicates).
    - Otherwise inserts a new row.
    - Commits at the end.

    Args:
        session: SQLAlchemy Session to use.
        recommendations: List of recommendation dicts with keys:
            condition_id, side, ai_probability, market_price, edge,
            confidence, reasoning, composite_score (optional).

    Returns:
        Count of upserted (inserted or updated) records.
    """
    required_fields = {
        "condition_id",
        "side",
        "ai_probability",
        "market_price",
        "edge",
        "confidence",
        "reasoning",
    }

    upserted = 0

    for rec in recommendations:
        # Validate required fields
        missing = required_fields - set(rec.keys())
        if missing:
            logger.warning("Skipping record missing fields %s: %s", missing, rec)
            continue

        # AI-04: Skip LOW confidence
        if rec["confidence"] == "LOW":
            logger.warning(
                "Skipping LOW confidence recommendation for condition_id=%s",
                rec["condition_id"],
            )
            continue

        # Upsert: check for existing active recommendation
        existing = (
            session.query(RecommendationRow)
            .filter_by(condition_id=rec["condition_id"], status="active")
            .first()
        )

        if existing is not None:
            # Update in place
            existing.side = rec["side"]
            existing.ai_probability = rec["ai_probability"]
            existing.market_price = rec["market_price"]
            existing.edge = rec["edge"]
            existing.confidence = rec["confidence"]
            existing.reasoning = rec["reasoning"]
            existing.composite_score = rec.get("composite_score")
        else:
            # Insert new row
            row = RecommendationRow(
                condition_id=rec["condition_id"],
                side=rec["side"],
                ai_probability=rec["ai_probability"],
                market_price=rec["market_price"],
                edge=rec["edge"],
                confidence=rec["confidence"],
                reasoning=rec["reasoning"],
                composite_score=rec.get("composite_score"),
                status="active",
            )
            session.add(row)

        upserted += 1

    session.commit()
    return upserted


# ---------------------------------------------------------------------------
# Click CLI commands (delegate to helpers above)
# ---------------------------------------------------------------------------


@click.group()
def cli() -> None:
    """Scout CLI: tools for the Polymarket analysis pipeline."""


@cli.command("export-candidates")
@click.option("--limit", default=50, show_default=True, help="Max markets to export.")
@click.option(
    "--binary-only/--no-binary-only",
    default=True,
    show_default=True,
    help="Only include binary (2-outcome) markets.",
)
def export_candidates(limit: int, binary_only: bool) -> None:
    """Export candidate markets as JSON array to stdout.

    Queries active markets joined with their latest price snapshot and
    outputs a JSON array suitable for piping to Claude Code for analysis.
    """
    session = get_session()
    try:
        data = get_candidates_from_db(session, limit=limit, binary_only=binary_only)
        click.echo(json.dumps(data, default=str))
    finally:
        session.close()


@cli.command("import-recommendations")
@click.argument("file", type=click.File("r"), default="-")
def import_recommendations(file) -> None:  # noqa: ANN001
    """Import AI recommendations from JSON (stdin or file) into DB.

    Reads a JSON array of recommendation objects and upserts them into
    the recommendations table. LOW confidence records are skipped.

    FILE defaults to stdin ('-') for pipeline use.
    """
    try:
        raw = file.read()
        records = json.loads(raw)
    except json.JSONDecodeError as exc:
        click.echo(f"Error: invalid JSON — {exc}", err=True)
        sys.exit(1)

    if not isinstance(records, list):
        click.echo("Error: expected a JSON array at top level.", err=True)
        sys.exit(1)

    session = get_session()
    try:
        count = upsert_recommendations(session, records)
        logger.info("Upserted %d recommendation(s).", count)
        click.echo(f"Upserted {count} recommendation(s).")
    finally:
        session.close()
