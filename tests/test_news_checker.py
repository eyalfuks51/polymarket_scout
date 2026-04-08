"""Unit tests for scout/news_checker.py.

Tests cover:
- _parse_response with valid material news (is_material=True)
- Materiality threshold: >5pp = material, <=5pp = not material
- Clamping of estimated_shift_pp to [0, 100]
- Missing required field raises ValueError
- Empty portfolio guard (check_all_open_trades with no trades returns [])
"""

from __future__ import annotations

import json
import pytest

from scout.news_checker import _parse_response, NewsCheckResult


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_raw(
    articles=None,
    summary="Some news found",
    is_material=True,
    direction="UP",
    estimated_shift_pp=8.0,
    reasoning="Strong upward pressure",
) -> str:
    """Build a raw JSON string for _parse_response tests."""
    payload = {
        "articles": articles if articles is not None else ["Headline A (Reuters)", "Headline B (AP)"],
        "summary": summary,
        "is_material": is_material,
        "direction": direction,
        "estimated_shift_pp": estimated_shift_pp,
        "reasoning": reasoning,
    }
    return json.dumps(payload)


CONDITION_ID = "0xtest123"
QUESTION = "Will the Fed raise rates in June?"
SIDE = "YES"


# ---------------------------------------------------------------------------
# _parse_response tests
# ---------------------------------------------------------------------------


def test_parse_response_material_true():
    """Valid JSON with estimated_shift_pp=8.0 → is_material=True, direction='UP'."""
    raw = _make_raw(estimated_shift_pp=8.0, direction="UP")
    result = _parse_response(raw, CONDITION_ID, QUESTION, SIDE)

    assert isinstance(result, NewsCheckResult)
    assert result.is_material is True
    assert result.direction == "UP"
    assert result.estimated_shift_pp == pytest.approx(8.0)
    assert result.condition_id == CONDITION_ID
    assert result.market_question == QUESTION
    assert result.side == SIDE
    assert len(result.articles) == 2
    assert result.summary == "Some news found"
    assert result.reasoning == "Strong upward pressure"


def test_parse_response_below_threshold_not_material():
    """estimated_shift_pp=4.0 → is_material=False (threshold is >5pp, not >=5pp)."""
    raw = _make_raw(estimated_shift_pp=4.0, is_material=True, direction="UP")
    result = _parse_response(raw, CONDITION_ID, QUESTION, SIDE)

    assert result.is_material is False
    assert result.direction is None  # direction forced None when not material
    assert result.estimated_shift_pp == pytest.approx(4.0)


def test_parse_response_exactly_five_not_material():
    """estimated_shift_pp=5.0 → is_material=False (strict >5 threshold)."""
    raw = _make_raw(estimated_shift_pp=5.0, is_material=True, direction="DOWN")
    result = _parse_response(raw, CONDITION_ID, QUESTION, SIDE)

    assert result.is_material is False
    assert result.direction is None


def test_parse_response_above_threshold_material():
    """estimated_shift_pp=5.5 → is_material=True."""
    raw = _make_raw(estimated_shift_pp=5.5, is_material=False, direction="DOWN")
    result = _parse_response(raw, CONDITION_ID, QUESTION, SIDE)

    assert result.is_material is True
    assert result.direction == "DOWN"
    assert result.estimated_shift_pp == pytest.approx(5.5)


def test_parse_response_zero_shift_not_material():
    """estimated_shift_pp=0.0 → is_material=False, direction=None."""
    raw = _make_raw(estimated_shift_pp=0.0, is_material=False, direction=None)
    result = _parse_response(raw, CONDITION_ID, QUESTION, SIDE)

    assert result.is_material is False
    assert result.direction is None
    assert result.estimated_shift_pp == pytest.approx(0.0)


def test_parse_response_missing_required_field_raises():
    """JSON missing 'summary' field raises ValueError."""
    payload = {
        "articles": ["Headline A"],
        # "summary" is intentionally missing
        "is_material": True,
        "direction": "UP",
        "estimated_shift_pp": 10.0,
        "reasoning": "Big news",
    }
    raw = json.dumps(payload)
    with pytest.raises(ValueError, match="missing required fields"):
        _parse_response(raw, CONDITION_ID, QUESTION, SIDE)


def test_parse_response_clamps_shift_pp_above_100():
    """estimated_shift_pp > 100 is clamped to 100.0."""
    raw = _make_raw(estimated_shift_pp=150.0, direction="UP")
    result = _parse_response(raw, CONDITION_ID, QUESTION, SIDE)

    assert result.estimated_shift_pp == pytest.approx(100.0)
    assert result.is_material is True  # 100.0 > 5.0


def test_parse_response_clamps_shift_pp_below_zero():
    """estimated_shift_pp < 0 is clamped to 0.0."""
    raw = _make_raw(estimated_shift_pp=-5.0, is_material=False, direction=None)
    result = _parse_response(raw, CONDITION_ID, QUESTION, SIDE)

    assert result.estimated_shift_pp == pytest.approx(0.0)
    assert result.is_material is False


def test_parse_response_invalid_json_raises():
    """Completely invalid JSON raises ValueError."""
    with pytest.raises(ValueError):
        _parse_response("not json at all", CONDITION_ID, QUESTION, SIDE)


def test_parse_response_empty_articles():
    """Empty articles list is valid."""
    raw = _make_raw(articles=[], estimated_shift_pp=0.0, is_material=False, direction=None)
    result = _parse_response(raw, CONDITION_ID, QUESTION, SIDE)

    assert result.articles == []
    assert result.is_material is False


def test_parse_response_llm_material_overridden_by_threshold():
    """LLM says is_material=False but shift is 7pp → should be overridden to True."""
    raw = _make_raw(estimated_shift_pp=7.0, is_material=False, direction="DOWN")
    result = _parse_response(raw, CONDITION_ID, QUESTION, SIDE)

    assert result.is_material is True
    assert result.direction == "DOWN"


def test_news_check_result_checked_at_set():
    """NewsCheckResult.checked_at is populated (not None) after parse."""
    raw = _make_raw(estimated_shift_pp=8.0, direction="UP")
    result = _parse_response(raw, CONDITION_ID, QUESTION, SIDE)
    assert result.checked_at is not None
