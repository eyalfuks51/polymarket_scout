"""Tests for v2 Telegram message formatting (format_v2_signal_message).

Tests cover:
- All required PIPE-04 fields appear in the message
- BUY_YES header
- BUY_NO header
- Edge formatting (positive and negative)
- send_v2_signal returns False when notifier is not configured
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from scout.notifications.telegram import TelegramNotifier


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def make_notifier(token: str = "test_token", chat_id: str = "test_chat") -> TelegramNotifier:
    return TelegramNotifier(token=token, chat_id=chat_id)


def make_unconfigured_notifier() -> TelegramNotifier:
    return TelegramNotifier(token="", chat_id="")


# ---------------------------------------------------------------------------
# Test 1: format_v2_signal_message contains all required PIPE-04 fields
# ---------------------------------------------------------------------------


def test_format_v2_signal_message_contains_all_fields():
    notifier = make_notifier()
    msg = notifier.format_v2_signal_message(
        market_question="Will the Fed cut rates in Q1 2025?",
        recommendation="BUY_YES",
        market_price=0.45,
        calibrated_prob=0.62,
        edge=0.17,
        confidence="HIGH",
        bear_summary="Inflation remains sticky preventing rate cuts.",
        bull_summary="Labor market softening signals imminent pivot.",
        total_cost_usd=0.023,
    )
    assert "Will the Fed cut rates in Q1 2025?" in msg
    assert "45.0%" in msg  # market_price as %
    assert "62.0%" in msg  # calibrated_prob as %
    assert "HIGH" in msg
    assert "Inflation remains sticky preventing rate cuts." in msg
    assert "Labor market softening signals imminent pivot." in msg
    assert "$0.023" in msg  # total cost


# ---------------------------------------------------------------------------
# Test 2: BUY_YES produces correct header
# ---------------------------------------------------------------------------


def test_format_v2_signal_message_buy_yes_header():
    notifier = make_notifier()
    msg = notifier.format_v2_signal_message(
        market_question="Test market?",
        recommendation="BUY_YES",
        market_price=0.40,
        calibrated_prob=0.60,
        edge=0.20,
        confidence="MEDIUM",
        bear_summary="Bears are weak.",
        bull_summary="Bulls are strong.",
        total_cost_usd=0.010,
    )
    assert "BUY_YES" in msg
    # Ensure it's labeled as a Signal
    assert "Signal" in msg


# ---------------------------------------------------------------------------
# Test 3: BUY_NO produces correct header
# ---------------------------------------------------------------------------


def test_format_v2_signal_message_buy_no_header():
    notifier = make_notifier()
    msg = notifier.format_v2_signal_message(
        market_question="Test market?",
        recommendation="BUY_NO",
        market_price=0.65,
        calibrated_prob=0.40,
        edge=-0.25,
        confidence="HIGH",
        bear_summary="Bears dominate.",
        bull_summary="Bulls overpriced.",
        total_cost_usd=0.015,
    )
    assert "BUY_NO" in msg
    assert "Signal" in msg


# ---------------------------------------------------------------------------
# Test 4: Edge formatting (positive edge shown with +)
# ---------------------------------------------------------------------------


def test_format_v2_signal_message_positive_edge():
    notifier = make_notifier()
    msg = notifier.format_v2_signal_message(
        market_question="Positive edge market?",
        recommendation="BUY_YES",
        market_price=0.40,
        calibrated_prob=0.55,
        edge=0.15,
        confidence="MEDIUM",
        bear_summary="Bear case.",
        bull_summary="Bull case.",
        total_cost_usd=0.005,
    )
    # Positive edge should appear with + sign
    assert "+15.0%" in msg or "+0.1" in msg or "15.0pp" in msg


# ---------------------------------------------------------------------------
# Test 5: Edge formatting (negative edge)
# ---------------------------------------------------------------------------


def test_format_v2_signal_message_negative_edge():
    notifier = make_notifier()
    msg = notifier.format_v2_signal_message(
        market_question="Negative edge market?",
        recommendation="BUY_NO",
        market_price=0.70,
        calibrated_prob=0.45,
        edge=-0.25,
        confidence="HIGH",
        bear_summary="Bear case.",
        bull_summary="Bull case.",
        total_cost_usd=0.007,
    )
    # Negative edge should appear with - sign
    assert "-25.0%" in msg or "-0.2" in msg or "25.0pp" in msg


# ---------------------------------------------------------------------------
# Test 6: send_v2_signal returns False when not configured
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_send_v2_signal_returns_false_when_not_configured():
    """send_v2_signal is a no-op returning False when notifier is not configured."""
    from scout.pipeline import AnalysisReport
    from scout.filters import FilterResult
    from scout.market_data import MarketData

    notifier = make_unconfigured_notifier()

    # Create a minimal mock AnalysisReport with BUY_YES debate_result
    debate_result = MagicMock()
    debate_result.recommendation = "BUY_YES"
    debate_result.calibrated_prob = 0.60
    debate_result.confidence = "HIGH"
    debate_result.bear_summary = "Bear."
    debate_result.bull_summary = "Bull."
    debate_result.total_cost_usd = 0.015

    market_data = MagicMock()
    market_data.question = "Test market?"
    market_data.market_price = 0.40

    report = MagicMock()
    report.market_data = market_data
    report.debate_result = debate_result
    report.total_cost_usd = 0.015

    result = await notifier.send_v2_signal(report)
    assert result is False


# ---------------------------------------------------------------------------
# Test 7: send_v2_signal returns False when debate_result is None
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_send_v2_signal_returns_false_when_no_debate_result():
    """send_v2_signal returns False when debate_result is None."""
    notifier = make_notifier()

    report = MagicMock()
    report.debate_result = None

    result = await notifier.send_v2_signal(report)
    assert result is False


# ---------------------------------------------------------------------------
# Test 8: send_v2_signal calls _send_message for BUY signal
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_send_v2_signal_calls_send_message_for_buy():
    """send_v2_signal calls _send_message when debate_result is BUY."""
    notifier = make_notifier()

    debate_result = MagicMock()
    debate_result.recommendation = "BUY_YES"
    debate_result.calibrated_prob = 0.65
    debate_result.confidence = "HIGH"
    debate_result.bear_summary = "Bear summary."
    debate_result.bull_summary = "Bull summary."
    debate_result.total_cost_usd = 0.012

    market_data = MagicMock()
    market_data.question = "Will X happen?"
    market_data.market_price = 0.45

    fv_result = MagicMock()
    fv_result.edge = 0.20

    report = MagicMock()
    report.market_data = market_data
    report.debate_result = debate_result
    report.fv_result = fv_result
    report.total_cost_usd = 0.012

    with patch.object(notifier, "_send_message", new_callable=AsyncMock) as mock_send:
        mock_send.return_value = True
        result = await notifier.send_v2_signal(report)

    assert result is True
    mock_send.assert_called_once()
    # Verify the message passed contains key fields
    call_args = mock_send.call_args[0][0]
    assert "Will X happen?" in call_args
    assert "BUY_YES" in call_args
