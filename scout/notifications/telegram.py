"""Telegram notification support: recommendation alerts and daily digest.

Provides TelegramNotifier with send_recommendation and send_daily_digest methods.
All failures are caught and logged at WARNING level; methods never raise.
"""

from __future__ import annotations

import logging

import httpx

logger = logging.getLogger(__name__)

_TELEGRAM_BASE = "https://api.telegram.org"

# Starting balance constant for total P&L calculation
_STARTING_BALANCE = 200.0


class TelegramNotifier:
    """Send Telegram messages for recommendation alerts and daily digests.

    Args:
        token: Telegram bot token (from BotFather / TELEGRAM_BOT_TOKEN env var).
        chat_id: Target Telegram chat ID (from TELEGRAM_CHAT_ID env var).
    """

    def __init__(self, token: str, chat_id: str) -> None:
        self._token = token
        self._chat_id = chat_id
        self._client: httpx.AsyncClient | None = None

    @property
    def _configured(self) -> bool:
        """Return True only when both token and chat_id are non-empty."""
        return bool(self._token and self._chat_id)

    def _get_client(self) -> httpx.AsyncClient:
        """Lazily create and return the shared httpx.AsyncClient."""
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=10.0)
        return self._client

    # ---------------------------------------------------------------------------
    # Public formatting helpers (testable without network)
    # ---------------------------------------------------------------------------

    def format_recommendation_message(
        self,
        market_question: str,
        side: str,
        entry_price: float,
        edge: float,
        position_size: float,
    ) -> str:
        """Format a recommendation alert message in HTML.

        Args:
            market_question: The market question text.
            side: Trade side (YES or NO).
            entry_price: Entry price as a decimal (e.g. 0.65 for 65¢).
            edge: Edge as a decimal fraction (e.g. 0.12 for 12%).
            position_size: Position size in USD.

        Returns:
            Formatted HTML string for Telegram sendMessage.
        """
        return (
            "<b>New Recommendation</b>\n\n"
            f"<b>Market:</b> {market_question}\n"
            f"<b>Side:</b> {side}\n"
            f"<b>Entry Price:</b> ${entry_price:.2f}\n"
            f"<b>Edge:</b> {edge:.1%}\n"
            f"<b>Position Size:</b> ${position_size:.2f}"
        )

    def format_reeval_alert_message(
        self,
        question: str,
        side: str,
        original_probability: float,
        new_probability: int,
        probability_shift: float,
        news_summary: str,
    ) -> str:
        """Format a position re-evaluation alert message in HTML.

        Args:
            question: The market question text.
            side: Position side (YES or NO).
            original_probability: Original probability estimate as a percentage (e.g. 65.0).
            new_probability: Updated probability estimate as an integer percentage.
            probability_shift: Change in probability in percentage points.
            news_summary: Summary of recent news that informed the re-evaluation.

        Returns:
            Formatted HTML string for Telegram sendMessage.
        """
        arrow = "\u2b06" if probability_shift >= 0 else "\u2b07"
        shift_str = f"{probability_shift:+.0f}pp {arrow}"
        return (
            "<b>Position Re-Evaluation Alert</b>\n\n"
            f"<b>Market:</b> {question}\n"
            f"<b>Side:</b> {side}\n"
            f"<b>Original Estimate:</b> {original_probability:.0f}%\n"
            f"<b>New Estimate:</b> {new_probability}%\n"
            f"<b>Shift:</b> {shift_str}\n\n"
            f"<b>News:</b> {news_summary}"
        )

    def format_daily_digest(self, stats: dict) -> str:
        """Format a daily digest message in HTML.

        Args:
            stats: Daily run statistics dict. Expected keys:
                scanned, filtered, recommendations, trades, positions_updated,
                resolved, balance, day_pnl, errors, open_positions, roi, win_rate.

        Returns:
            Formatted HTML string for Telegram sendMessage.
        """
        scanned = stats.get("scanned", 0)
        recommendations = stats.get("recommendations", 0)
        trades = stats.get("trades", 0)
        open_positions = stats.get("open_positions", 0)
        balance = stats.get("balance", 0.0)
        day_pnl = stats.get("day_pnl", 0.0)
        roi = stats.get("roi", 0.0)
        win_rate = stats.get("win_rate", 0.0)

        total_pnl = balance - _STARTING_BALANCE

        trades_line = "No new trades" if trades == 0 else f"{trades} new trades"

        return (
            "<b>Daily Digest</b>\n\n"
            f"<b>Scan:</b> {scanned} markets scanned, {recommendations} recommendations\n"
            f"<b>Trades:</b> {trades_line}\n"
            "<b>Portfolio:</b>\n"
            f"  Open Positions: {open_positions}\n"
            f"  Balance: ${balance:.2f}\n"
            f"  Day P&L: {day_pnl:+.2f}\n"
            f"  Total P&L: ${total_pnl:.2f}\n"
            f"  ROI: {roi:.1%}\n"
            f"  Win Rate: {win_rate:.1%}"
        )

    # ---------------------------------------------------------------------------
    # Public async send methods
    # ---------------------------------------------------------------------------

    async def send_recommendation(
        self,
        market_question: str,
        side: str,
        entry_price: float,
        edge: float,
        position_size: float,
    ) -> bool:
        """Send a recommendation alert via Telegram.

        Returns True on success, False on any failure (exceptions are logged).

        Args:
            market_question: The market question text.
            side: Trade side (YES or NO).
            entry_price: Entry price as a decimal fraction.
            edge: Edge as a decimal fraction.
            position_size: Position size in USD.

        Returns:
            True if the message was sent successfully, False otherwise.
        """
        if not self._configured:
            return False
        text = self.format_recommendation_message(
            market_question=market_question,
            side=side,
            entry_price=entry_price,
            edge=edge,
            position_size=position_size,
        )
        try:
            return await self._send_message(text)
        except Exception as exc:  # noqa: BLE001
            logger.warning("send_recommendation failed: %s", exc)
            return False

    async def send_daily_digest(self, stats: dict) -> bool:
        """Send a daily digest message via Telegram.

        Returns True on success, False on any failure (exceptions are logged).

        Args:
            stats: Daily run statistics dict.

        Returns:
            True if the message was sent successfully, False otherwise.
        """
        if not self._configured:
            return False
        text = self.format_daily_digest(stats)
        try:
            return await self._send_message(text)
        except Exception as exc:  # noqa: BLE001
            logger.warning("send_daily_digest failed: %s", exc)
            return False

    async def send_reeval_alert(
        self,
        question: str,
        side: str,
        original_probability: float,
        new_probability: int,
        probability_shift: float,
        news_summary: str,
    ) -> bool:
        """Send a position re-evaluation alert via Telegram.

        Returns True on success, False on any failure (exceptions are logged).

        Args:
            question: The market question text.
            side: Position side (YES or NO).
            original_probability: Original probability estimate as a percentage.
            new_probability: Updated probability estimate as an integer percentage.
            probability_shift: Change in probability in percentage points.
            news_summary: Summary of recent news that informed the re-evaluation.

        Returns:
            True if the message was sent successfully, False otherwise.
        """
        if not self._configured:
            return False
        text = self.format_reeval_alert_message(
            question=question,
            side=side,
            original_probability=original_probability,
            new_probability=new_probability,
            probability_shift=probability_shift,
            news_summary=news_summary,
        )
        try:
            return await self._send_message(text)
        except Exception as exc:  # noqa: BLE001
            logger.warning("send_reeval_alert failed: %s", exc)
            return False

    # ---------------------------------------------------------------------------
    # Internal HTTP method
    # ---------------------------------------------------------------------------

    async def _send_message(self, text: str, parse_mode: str = "HTML") -> bool:
        """POST a message to the Telegram sendMessage endpoint.

        Args:
            text: Message text (HTML or plain).
            parse_mode: Telegram parse mode, default "HTML".

        Returns:
            True if the API returned 200 with {"ok": true}, False otherwise.
        """
        url = f"{_TELEGRAM_BASE}/bot{self._token}/sendMessage"
        try:
            client = self._get_client()
            response = await client.post(
                url,
                json={
                    "chat_id": self._chat_id,
                    "text": text,
                    "parse_mode": parse_mode,
                },
            )
            if response.status_code != 200:
                logger.warning(
                    "Telegram API returned status %d: %s",
                    response.status_code,
                    response.text[:200],
                )
                return False
            data = response.json()
            if not data.get("ok"):
                logger.warning("Telegram API returned ok=false: %s", data)
                return False
            return True
        except httpx.RequestError as exc:
            logger.warning("Telegram request error: %s", exc)
            return False
        except httpx.HTTPStatusError as exc:
            logger.warning("Telegram HTTP status error: %s", exc)
            return False

    # ---------------------------------------------------------------------------
    # Lifecycle
    # ---------------------------------------------------------------------------

    async def close(self) -> None:
        """Close the httpx client if it was created."""
        if self._client is not None:
            await self._client.aclose()
            self._client = None
