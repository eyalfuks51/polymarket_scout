"""Unit tests for scout/news_reeval.py — _compute_action() threshold logic.

Tests are pure Python (no LLM calls). Covers all 9 threshold cases from 31-01-PLAN.md.
"""

from __future__ import annotations

import pytest

from scout.news_reeval import _compute_action


# ---------------------------------------------------------------------------
# _compute_action() threshold tests
# ---------------------------------------------------------------------------


def test_compute_action_add_yes_delta_plus_6():
    """delta_pp=+6.0, side='YES', spread=0.05 → ADD (delta_pp > 5pp toward YES position)."""
    action, exit_reason = _compute_action(delta_pp=6.0, side="YES", spread=0.05)
    assert action == "ADD"
    assert exit_reason is None


def test_compute_action_exit_yes_delta_minus_6():
    """delta_pp=-6.0, side='YES', spread=0.05 → EXIT (delta_pp > 5pp against YES position — market moving DOWN)."""
    action, exit_reason = _compute_action(delta_pp=-6.0, side="YES", spread=0.05)
    assert action == "EXIT"
    assert exit_reason is not None


def test_compute_action_exit_no_delta_plus_6():
    """delta_pp=+6.0, side='NO', spread=0.05 → EXIT (delta_pp > 5pp toward YES = against NO position)."""
    action, exit_reason = _compute_action(delta_pp=6.0, side="NO", spread=0.05)
    assert action == "EXIT"
    assert exit_reason is not None


def test_compute_action_add_no_delta_minus_6():
    """delta_pp=-6.0, side='NO', spread=0.05 → ADD (delta_pp > 5pp against YES = toward NO position)."""
    action, exit_reason = _compute_action(delta_pp=-6.0, side="NO", spread=0.05)
    assert action == "ADD"
    assert exit_reason is None


def test_compute_action_hold_yes_delta_plus_4_9():
    """delta_pp=+4.9, side='YES', spread=0.05 → HOLD (below threshold)."""
    action, exit_reason = _compute_action(delta_pp=4.9, side="YES", spread=0.05)
    assert action == "HOLD"
    assert exit_reason is None


def test_compute_action_hold_yes_delta_exactly_5():
    """delta_pp=+5.0, side='YES', spread=0.05 → HOLD (strict greater-than, not >=)."""
    action, exit_reason = _compute_action(delta_pp=5.0, side="YES", spread=0.05)
    assert action == "HOLD"
    assert exit_reason is None


def test_compute_action_exit_spread_below_min():
    """delta_pp=0.0, side='YES', spread=0.02 → EXIT (spread < 3pp = edge gone)."""
    action, exit_reason = _compute_action(delta_pp=0.0, side="YES", spread=0.02)
    assert action == "EXIT"
    assert exit_reason is not None


def test_compute_action_exit_spread_none():
    """delta_pp=0.0, side='YES', spread=None → EXIT (fail-closed: None spread)."""
    action, exit_reason = _compute_action(delta_pp=0.0, side="YES", spread=None)
    assert action == "EXIT"
    assert exit_reason == "news_stop_loss"


def test_compute_action_exit_spread_none_with_negative_delta():
    """delta_pp=-6.0, side='YES', spread=None → EXIT (EXIT wins over spread=None)."""
    action, exit_reason = _compute_action(delta_pp=-6.0, side="YES", spread=None)
    assert action == "EXIT"
    assert exit_reason == "news_stop_loss"
