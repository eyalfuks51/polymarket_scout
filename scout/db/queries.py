"""Database query helpers for SCOUT pipeline persistence."""

from __future__ import annotations

import datetime

from sqlalchemy.orm import Session

from scout.db.models import TokenUsageLogRow


def log_token_usage(
    session: Session,
    run_id: str,
    pipeline: str,
    agents: list[tuple[str, int, int]],
    markets_analyzed: int,
) -> None:
    """Bulk-insert one TokenUsageLogRow per agent into token_usage_logs.

    Args:
        session: SQLAlchemy session (caller must commit).
        run_id: UUID string shared across all agents in this run.
        pipeline: "v1" or "v2".
        agents: List of (agent_name, input_tokens, output_tokens) tuples.
        markets_analyzed: Number of markets processed in this run.
    """
    logged_at = datetime.datetime.now(datetime.UTC)
    for agent_name, input_tokens, output_tokens in agents:
        row = TokenUsageLogRow(
            run_id=run_id,
            pipeline=pipeline,
            agent=agent_name,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            markets_analyzed=markets_analyzed,
            logged_at=logged_at,
        )
        session.add(row)
