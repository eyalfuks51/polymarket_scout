"""Calibration tracker: fill resolved outcomes and compute bucket metrics.

Tracks AI prediction accuracy by recording actual outcomes when markets
resolve and grouping predictions into probability buckets for calibration
analysis (reliability diagrams).
"""

from __future__ import annotations

import datetime
import logging
from dataclasses import dataclass

from sqlalchemy.orm import Session

from scout.db.models import CalibrationLogRow

logger = logging.getLogger(__name__)


@dataclass
class CalibrationBucket:
    """Aggregated calibration metrics for one probability bucket.

    Attributes:
        label: Bucket range string, e.g. "60-70".
        count: Number of predictions in this bucket.
        avg_predicted: Mean AI probability (0-100 scale) within bucket.
        avg_actual: Mean actual outcome (0.0 or 1.0 averaged).
        calibration_error: avg_predicted/100 - avg_actual
                           Positive = overconfident, negative = underconfident.
    """

    label: str
    count: int
    avg_predicted: float
    avg_actual: float
    calibration_error: float


class CalibrationTracker:
    """Track AI prediction accuracy against actual market outcomes.

    Args:
        session: SQLAlchemy Session for DB reads/writes.
    """

    def __init__(self, session: Session) -> None:
        self.session = session

    def fill_outcome(
        self,
        condition_id: str,
        actual_outcome: float,
        resolved_at: datetime.datetime,
    ) -> int:
        """Record the actual outcome for all calibration logs of a resolved market.

        Updates all CalibrationLogRow entries for this condition_id where
        actual_outcome is currently NULL.

        Args:
            condition_id: The resolved market's condition ID.
            actual_outcome: 1.0 for YES resolution, 0.0 for NO resolution.
            resolved_at: Timestamp when the market resolved.

        Returns:
            Number of CalibrationLogRow entries updated.
        """
        rows = (
            self.session.query(CalibrationLogRow)
            .filter(
                CalibrationLogRow.condition_id == condition_id,
                CalibrationLogRow.actual_outcome.is_(None),
            )
            .all()
        )
        for row in rows:
            row.actual_outcome = actual_outcome
            row.resolved_at = resolved_at

        self.session.commit()
        count = len(rows)
        logger.info(
            "fill_outcome %s -> %.1f: updated %d calibration log(s)",
            condition_id,
            actual_outcome,
            count,
        )
        return count

    def compute_buckets(self) -> list[CalibrationBucket]:
        """Group resolved calibration logs into probability buckets.

        Buckets span 0-10, 10-20, ..., 90-100 based on ai_probability.
        Empty buckets are omitted.

        Returns:
            List of CalibrationBucket sorted by bucket lower bound.
        """
        resolved_rows = (
            self.session.query(CalibrationLogRow)
            .filter(CalibrationLogRow.actual_outcome.isnot(None))
            .all()
        )

        if not resolved_rows:
            return []

        # Group by 10-point bucket
        buckets: dict[int, list[CalibrationLogRow]] = {}
        for row in resolved_rows:
            # Clamp 100 into the 90-100 bucket (bucket lower = 90)
            lower = min(int(row.ai_probability // 10) * 10, 90)
            buckets.setdefault(lower, []).append(row)

        result: list[CalibrationBucket] = []
        for lower in sorted(buckets.keys()):
            upper = lower + 10
            rows = buckets[lower]
            avg_predicted = sum(r.ai_probability for r in rows) / len(rows)
            avg_actual = sum(r.actual_outcome for r in rows) / len(rows)  # type: ignore[arg-type]
            calibration_error = (avg_predicted / 100.0) - avg_actual
            result.append(
                CalibrationBucket(
                    label=f"{lower}-{upper}",
                    count=len(rows),
                    avg_predicted=avg_predicted,
                    avg_actual=avg_actual,
                    calibration_error=calibration_error,
                )
            )

        return result
