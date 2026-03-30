"""Unit tests for TelegramNotifier: message formatting and error resilience."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from scout.notifications.telegram import TelegramNotifier


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def make_notifier(token: str = "test_token", chat_id: str = "test_chat") -> TelegramNotifier:
    return TelegramNotifier(token=token, chat_id=chat_id)


# ---------------------------------------------------------------------------
# Test 1: format_recommendation_message formatting
# ---------------------------------------------------------------------------


def test_format_recommendation_message_contains_required_fields():
    notifier = make_notifier()
    msg = notifier.format_recommendation_message(
        market_question="Will X happen?",
        side="YES",
        entry_price=0.65,
        edge=0.12,
        position_size=45.50,
    )
    assert "Will X happen?" in msg
    assert "YES" in msg
    assert "$0.65" in msg
    assert "12.0%" in msg
    assert "$45.50" in msg


# ---------------------------------------------------------------------------
# Test 2: format_daily_digest formatting
# ---------------------------------------------------------------------------


def test_format_daily_digest_contains_required_fields():
    notifier = make_notifier()
    stats = {
        "scanned": 150,
        "filtered": 30,
        "recommendations": 3,
        "trades": 2,
        "positions_updated": 5,
        "resolved": 1,
        "balance": 210.50,
        "day_pnl": 4.75,
        "errors": 0,
        "open_positions": 5,
        "roi": 0.0525,
        "win_rate": 0.75,
    }
    msg = notifier.format_daily_digest(stats)
    assert "5" in msg          # open_positions
    assert "+4.75" in msg      # day_pnl with + sign
    assert "$210.50" in msg    # balance
    assert "5.2%" in msg       # ROI percentage
    assert "75.0%" in msg      # win_rate percentage


# ---------------------------------------------------------------------------
# Test 3: format_daily_digest "No new trades" when trades=0
# ---------------------------------------------------------------------------


def test_format_daily_digest_no_new_trades():
    notifier = make_notifier()
    stats = {
        "scanned": 50,
        "filtered": 10,
        "recommendations": 0,
        "trades": 0,
        "positions_updated": 2,
        "resolved": 0,
        "balance": 200.0,
        "day_pnl": 0.0,
        "errors": 0,
        "open_positions": 2,
        "roi": 0.0,
        "win_rate": 0.0,
    }
    msg = notifier.format_daily_digest(stats)
    assert "No new trades" in msg


# ---------------------------------------------------------------------------
# Test 4: send_recommendation returns False and logs on httpx.RequestError
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_send_recommendation_returns_false_on_request_error(caplog):
    notifier = make_notifier()
    with patch.object(
        notifier,
        "_send_message",
        new_callable=AsyncMock,
        side_effect=httpx.RequestError("network error"),
    ):
        with caplog.at_level("WARNING"):
            result = await notifier.send_recommendation(
                market_question="Test?",
                side="YES",
                entry_price=0.5,
                edge=0.1,
                position_size=10.0,
            )
    assert result is False


# ---------------------------------------------------------------------------
# Test 5: send_daily_digest returns False on non-200 status
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_send_daily_digest_returns_false_on_http_error(caplog):
    notifier = make_notifier()
    stats = {
        "scanned": 10,
        "filtered": 0,
        "recommendations": 0,
        "trades": 0,
        "balance": 200.0,
        "day_pnl": 0.0,
        "errors": 0,
        "open_positions": 0,
        "roi": 0.0,
        "win_rate": 0.0,
    }
    with patch.object(
        notifier,
        "_send_message",
        new_callable=AsyncMock,
        return_value=False,
    ):
        with caplog.at_level("WARNING"):
            result = await notifier.send_daily_digest(stats)
    assert result is False


# ---------------------------------------------------------------------------
# Test 6: send_recommendation returns True on successful 200 response
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_send_recommendation_returns_true_on_success():
    notifier = make_notifier()
    with patch.object(
        notifier,
        "_send_message",
        new_callable=AsyncMock,
        return_value=True,
    ):
        result = await notifier.send_recommendation(
            market_question="Will Y happen?",
            side="NO",
            entry_price=0.35,
            edge=0.08,
            position_size=20.0,
        )
    assert result is True


# ---------------------------------------------------------------------------
# Test 7: Empty token/chat_id causes send methods to return False without HTTP calls
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_unconfigured_notifier_returns_false_without_http_calls():
    notifier = make_notifier(token="", chat_id="")
    assert not notifier._configured

    with patch("httpx.AsyncClient") as mock_client:
        result_rec = await notifier.send_recommendation(
            market_question="Test?",
            side="YES",
            entry_price=0.5,
            edge=0.1,
            position_size=10.0,
        )
        result_digest = await notifier.send_daily_digest({"trades": 0, "scanned": 0,
            "filtered": 0, "recommendations": 0, "balance": 200.0,
            "day_pnl": 0.0, "errors": 0, "open_positions": 0, "roi": 0.0, "win_rate": 0.0})

    mock_client.assert_not_called()
    assert result_rec is False
    assert result_digest is False


# ---------------------------------------------------------------------------
# Reeval alert tests (Plan 13-02)
# ---------------------------------------------------------------------------


def test_format_reeval_alert_message_contains_required_fields():
    """Test 1: format_reeval_alert_message returns HTML with required fields."""
    notifier = make_notifier()
    msg = notifier.format_reeval_alert_message(
        question="Will X happen?",
        side="YES",
        original_probability=65.0,
        new_probability=78,
        probability_shift=13.0,
        news_summary="Recent developments suggest major shift.",
    )
    assert "Will X happen?" in msg
    assert "YES" in msg
    assert "65%" in msg
    assert "78%" in msg
    assert "+13" in msg
    assert "Recent developments suggest major shift." in msg
    assert "Re-Evaluation" in msg


def test_format_reeval_alert_message_downward_shift():
    """format_reeval_alert_message shows down indicator for negative shift."""
    notifier = make_notifier()
    msg = notifier.format_reeval_alert_message(
        question="Will Y fall?",
        side="NO",
        original_probability=80.0,
        new_probability=65,
        probability_shift=-15.0,
        news_summary="Bad news.",
    )
    assert "-15" in msg


@pytest.mark.asyncio
async def test_send_reeval_alert_calls_send_message_when_configured():
    """Test 2: send_reeval_alert calls _send_message with formatted HTML when configured."""
    notifier = make_notifier()
    with patch.object(
        notifier,
        "_send_message",
        new_callable=AsyncMock,
        return_value=True,
    ) as mock_send:
        result = await notifier.send_reeval_alert(
            question="Will X happen?",
            side="YES",
            original_probability=65.0,
            new_probability=78,
            probability_shift=13.0,
            news_summary="Big news.",
        )
    assert result is True
    mock_send.assert_called_once()
    call_text = mock_send.call_args[0][0]
    assert "Will X happen?" in call_text


@pytest.mark.asyncio
async def test_send_reeval_alert_returns_false_when_not_configured():
    """Test 3: send_reeval_alert returns False when Telegram not configured."""
    notifier = make_notifier(token="", chat_id="")
    with patch.object(notifier, "_send_message", new_callable=AsyncMock) as mock_send:
        result = await notifier.send_reeval_alert(
            question="Will X happen?",
            side="YES",
            original_probability=65.0,
            new_probability=78,
            probability_shift=13.0,
            news_summary="Big news.",
        )
    assert result is False
    mock_send.assert_not_called()
