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

from scout.db.models import CalibrationLogRow, MarketRow

logger = logging.getLogger(__name__)


_MIN_CATEGORY_SAMPLES = 5
_MIN_TOTAL_SAMPLES = 10

# Canonical category names for grouping
_CATEGORY_ALIASES: dict[str, str] = {
    "sports": "sports",
    "sport": "sports",
    "politics": "politics",
    "political": "politics",
    "us politics": "politics",
    "crypto": "crypto",
    "cryptocurrency": "crypto",
    "geopolitics": "geopolitics",
    "global politics": "geopolitics",
    "culture": "culture",
    "entertainment": "culture",
    "pop culture": "culture",
    "science": "science",
    "technology": "science",
    "tech": "science",
}


def _normalize_category(raw: str | None) -> str:
    """Map a raw market category to a canonical name, or 'other'."""
    if not raw:
        return "other"
    key = raw.strip().lower()
    return _CATEGORY_ALIASES.get(key, key)


@dataclass
class BrierScore:
    """Rolling Brier score for a market category.

    Attributes:
        category: Canonical category name.
        score: Brier score (lower is better; 0 = perfect, 0.25 = coin flip).
        count: Number of resolved predictions in this category.
        sufficient: True if count >= MIN_CATEGORY_SAMPLES.
        avg_predicted: Mean predicted probability (0-1 scale).
        avg_actual: Mean actual outcome.
        bias: avg_predicted - avg_actual (positive = overconfident).
    """

    category: str
    score: float
    count: int
    sufficient: bool
    avg_predicted: float
    avg_actual: float
    bias: float


@dataclass
class CalibrationBucket:
    """Aggregated calibration metrics for one probability bucket.

    Attributes:
        label: Bucket range string, e.g. "60-70".
        count: Number of predictions in this bucket.
        avg_predicted: Mean AI probability (0-1 scale) within bucket.
        avg_actual: Mean actual outcome (0.0 or 1.0 averaged).
        calibration_error: avg_predicted - avg_actual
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

    def compute_brier_scores(self) -> list[BrierScore]:
        """Compute rolling Brier score per market category.

        Joins CalibrationLogRow with MarketRow for category, groups by
        canonical category, and computes Brier = (1/N) * sum((p - o)^2).

        Categories with fewer than MIN_CATEGORY_SAMPLES resolved markets
        are returned with sufficient=False.

        Returns:
            List of BrierScore sorted by category name.
        """
        rows = (
            self.session.query(CalibrationLogRow, MarketRow.category)
            .join(MarketRow, CalibrationLogRow.condition_id == MarketRow.condition_id)
            .filter(CalibrationLogRow.actual_outcome.isnot(None))
            .all()
        )

        if not rows:
            return []

        # Group by canonical category
        by_category: dict[str, list[tuple[float, float]]] = {}
        for cal_row, raw_category in rows:
            cat = _normalize_category(raw_category)
            prob = cal_row.ai_probability / 100.0  # scale to 0-1
            outcome = float(cal_row.actual_outcome)
            by_category.setdefault(cat, []).append((prob, outcome))

        results: list[BrierScore] = []
        for cat in sorted(by_category.keys()):
            pairs = by_category[cat]
            n = len(pairs)
            sufficient = n >= _MIN_CATEGORY_SAMPLES
            brier = sum((p - o) ** 2 for p, o in pairs) / n
            avg_pred = sum(p for p, _ in pairs) / n
            avg_actual = sum(o for _, o in pairs) / n
            bias = avg_pred - avg_actual
            results.append(
                BrierScore(
                    category=cat,
                    score=brier,
                    count=n,
                    sufficient=sufficient,
                    avg_predicted=avg_pred,
                    avg_actual=avg_actual,
                    bias=bias,
                )
            )

        return results

    def export_calibration_data(self) -> dict:
        """Export all calibration data as a JSON-serializable dict.

        Includes Brier scores by category, calibration buckets, and
        resolved prediction count. Used by the auto-tune agent and CLI.

        Returns:
            Dict with keys: brier_scores, buckets, total_resolved,
            sufficient_for_tuning.
        """
        brier_scores = self.compute_brier_scores()
        buckets = self.compute_buckets()

        total_resolved = sum(b.count for b in brier_scores)

        return {
            "total_resolved": total_resolved,
            "sufficient_for_tuning": total_resolved >= _MIN_TOTAL_SAMPLES,
            "brier_scores": [
                {
                    "category": b.category,
                    "score": round(b.score, 4),
                    "count": b.count,
                    "sufficient": b.sufficient,
                    "avg_predicted": round(b.avg_predicted, 4),
                    "avg_actual": round(b.avg_actual, 4),
                    "bias": round(b.bias, 4),
                }
                for b in brier_scores
            ],
            "buckets": [
                {
                    "label": b.label,
                    "count": b.count,
                    "avg_predicted": round(b.avg_predicted, 4),
                    "avg_actual": round(b.avg_actual, 4),
                    "calibration_error": round(b.calibration_error, 4),
                }
                for b in buckets
            ],
        }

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
            avg_predicted = sum(r.ai_probability for r in rows) / len(rows) / 100.0
            avg_actual = sum(r.actual_outcome for r in rows) / len(rows)  # type: ignore[arg-type]
            calibration_error = avg_predicted - avg_actual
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
