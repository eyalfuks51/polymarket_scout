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

        usage = stats.get("usage", {})
        usage_line = ""
        if usage and usage.get("total_calls", 0) > 0:
            usage_line = (
                "\n<b>Token Usage:</b>\n"
                f"  Calls: {usage['total_calls']} "
                f"(T1: {int(usage.get('tier1', {}).get('calls', 0))}, "
                f"T2: {int(usage.get('tier2', {}).get('calls', 0))})\n"
                f"  Tokens: {usage['total_input_tokens']:,} in / "
                f"{usage['total_output_tokens']:,} out\n"
                f"  Cost: ${usage['total_cost_usd']:.4f}"
            )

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
            f"{usage_line}"
        )

    def format_weekly_calibration(self, calibration_data: dict) -> str:
        """Format a weekly calibration digest message in HTML.

        Args:
            calibration_data: Dict from CalibrationTracker.export_calibration_data().

        Returns:
            Formatted HTML string for Telegram sendMessage.
        """
        total = calibration_data.get("total_resolved", 0)
        brier_scores = calibration_data.get("brier_scores", [])

        lines = ["<b>Weekly Calibration Report</b>\n"]
        lines.append(f"<b>Resolved Markets:</b> {total}\n")

        if not brier_scores:
            lines.append("No resolved markets yet — calibration pending.")
            return "\n".join(lines)

        lines.append("<b>Brier Scores by Category:</b>")
        for b in brier_scores:
            cat = b["category"].capitalize()
            if b["sufficient"]:
                bias = b["bias"]
                bias_label = "overconfident" if bias > 0.02 else "underconfident" if bias < -0.02 else "well-calibrated"
                lines.append(f"  {cat}: {b['score']:.3f} ({b['count']} mkts, {bias_label})")
            else:
                lines.append(f"  {cat}: insufficient data ({b['count']}/{5} needed)")

        return "\n".join(lines)

    def format_v2_signal_message(
        self,
        market_question: str,
        recommendation: str,
        market_price: float,
        calibrated_prob: float,
        edge: float,
        confidence: str,
        bear_summary: str,
        bull_summary: str,
        total_cost_usd: float,
    ) -> str:
        """Format a v2.0 BUY signal alert message in HTML.

        Args:
            market_question: The market question text.
            recommendation: BUY_YES or BUY_NO.
            market_price: Current market price as a decimal (e.g. 0.45 for 45%).
            calibrated_prob: Calibrated probability as a decimal (e.g. 0.62 for 62%).
            edge: Edge as a decimal fraction (e.g. 0.17 for 17pp).
            confidence: Confidence level (HIGH/MEDIUM/LOW).
            bear_summary: One-line bear case summary.
            bull_summary: One-line bull case summary.
            total_cost_usd: Total analysis cost in USD.

        Returns:
            Formatted HTML string for Telegram sendMessage.
        """
        return (
            f"<b>{recommendation} Signal</b>\n\n"
            f"<b>Market:</b> {market_question}\n"
            f"<b>Market Price:</b> {market_price:.1%}\n"
            f"<b>Calibrated Prob:</b> {calibrated_prob:.1%}\n"
            f"<b>Edge:</b> {edge:+.1%} ({abs(edge) * 100:.1f}pp)\n"
            f"<b>Confidence:</b> {confidence}\n\n"
            f"<b>Bear:</b> {bear_summary}\n"
            f"<b>Bull:</b> {bull_summary}\n\n"
            f"<i>Analysis cost: ${total_cost_usd:.3f}</i>"
        )

    def format_news_action_alert(
        self,
        market_question: str,
        side: str,
        original_fair_value: float,
        updated_fair_value: float,
        delta_pp: float,
        action: str,
        reasoning: str,
        exit_reason: str | None = None,
    ) -> str:
        """Format a news-based ADD or EXIT action alert for Telegram (HTML).

        Args:
            market_question: The market question text.
            side: Position side (YES or NO).
            original_fair_value: Original fair value as a decimal (e.g. 0.65 for 65%).
            updated_fair_value: Updated fair value as a decimal (e.g. 0.72 for 72%).
            delta_pp: Probability shift in percentage points (signed).
            action: "ADD" or "EXIT".
            reasoning: One-paragraph synthesis explanation.
            exit_reason: Optional exit reason tag ("news_stop_loss", "news_take_profit", or None).

        Returns:
            Formatted HTML string for Telegram sendMessage.
        """
        action_label = "BUY (ADD)" if action == "ADD" else "EXIT"
        arrow = "\u2b06" if delta_pp >= 0 else "\u2b07"
        exit_tag = f"\n<b>Exit Reason:</b> {exit_reason}" if exit_reason else ""
        return (
            f"<b>News Action: {action_label}</b>\n\n"
            f"<b>Market:</b> {market_question}\n"
            f"<b>Side:</b> {side}\n"
            f"<b>Original Fair Value:</b> {original_fair_value * 100:.1f}%\n"
            f"<b>Updated Fair Value:</b> {updated_fair_value * 100:.1f}%\n"
            f"<b>Delta:</b> {delta_pp:+.1f}pp {arrow}\n"
            f"<b>Action:</b> {action}{exit_tag}\n\n"
            f"<b>Reasoning:</b> {reasoning}"
        )

    async def send_news_action_alert(self, result: object) -> bool:
        """Send a Telegram alert for an ADD or EXIT action from news re-evaluation.

        Args:
            result: ReEvalResult instance with market_question, side, original_fair_value,
                updated_fair_value, delta_pp, action, reasoning, exit_reason fields.

        Returns:
            True if sent successfully, False if not configured or any failure occurs.
        """
        if not self._configured:
            logger.warning("send_news_action_alert: Telegram not configured — skipping")
            return False
        msg = self.format_news_action_alert(
            market_question=getattr(result, "market_question", ""),
            side=getattr(result, "side", ""),
            original_fair_value=getattr(result, "original_fair_value", 0.0),
            updated_fair_value=getattr(result, "updated_fair_value", 0.0),
            delta_pp=getattr(result, "delta_pp", 0.0),
            action=getattr(result, "action", ""),
            reasoning=getattr(result, "reasoning", ""),
            exit_reason=getattr(result, "exit_reason", None),
        )
        try:
            return await self._send_message(msg)
        except Exception as exc:  # noqa: BLE001
            logger.warning("send_news_action_alert failed: %s", exc)
            return False

    async def send_v2_signal(self, report: object) -> bool:  # type: ignore[type-arg]
        """Send a v2.0 BUY signal alert via Telegram.

        Args:
            report: AnalysisReport instance with market_data, debate_result,
                fv_result, and total_cost_usd fields.

        Returns:
            True if sent successfully, False if not configured, debate_result
            is None, or any failure occurs (exceptions are logged).
        """
        if not self._configured:
            return False

        # Import AnalysisReport at function level to avoid circular imports
        from scout.pipeline import AnalysisReport  # noqa: PLC0415

        if not isinstance(report, AnalysisReport):
            # Allow duck-typed callers (e.g. tests with MagicMock)
            pass

        debate_result = getattr(report, "debate_result", None)
        if debate_result is None:
            return False

        market_data = report.market_data  # type: ignore[union-attr]
        fv_result = getattr(report, "fv_result", None)
        edge = fv_result.edge if fv_result is not None else 0.0

        text = self.format_v2_signal_message(
            market_question=market_data.question,
            recommendation=debate_result.recommendation,
            market_price=market_data.market_price,
            calibrated_prob=debate_result.calibrated_prob,
            edge=edge,
            confidence=debate_result.confidence,
            bear_summary=debate_result.bear_summary,
            bull_summary=debate_result.bull_summary,
            total_cost_usd=report.total_cost_usd,  # type: ignore[union-attr]
        )
        try:
            return await self._send_message(text)
        except Exception as exc:  # noqa: BLE001
            logger.warning("send_v2_signal failed: %s", exc)
            return False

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

    # Portfolio digest (v2.0 paper trading MTM summary)

    _BANKROLL = 1000.0  # Starting bankroll for v2.0 paper trades

    def format_portfolio_digest(self, stats: dict) -> str:
        """Format a v2.0 paper portfolio MTM summary message in HTML.

        Args:
            stats: MTM result dict from run_mtm(). Expected keys:
                prices_updated, settled, balance, unrealized_pnl,
                realized_pnl, win_rate, open_count.

        Returns:
            Formatted HTML string for Telegram sendMessage.
        """
        open_count = stats.get("open_count", 0)
        balance = stats.get("balance", 0.0)
        unrealized_pnl = stats.get("unrealized_pnl", 0.0)
        realized_pnl = stats.get("realized_pnl", 0.0)
        win_rate = stats.get("win_rate", 0.0)
        prices_updated = stats.get("prices_updated", 0)
        settled = stats.get("settled", 0)

        roi = realized_pnl / self._BANKROLL

        sign_u = "+" if unrealized_pnl >= 0 else ""
        sign_r = "+" if realized_pnl >= 0 else ""
        roi_sign = "+" if roi >= 0 else ""

        return (
            "<b>v2.0 Paper Portfolio</b>\n\n"
            f"Open trades: {open_count}\n"
            f"Balance: ${balance:.2f}\n"
            f"Unrealized P&L: {sign_u}${unrealized_pnl:.2f}\n"
            f"Realized P&L: {sign_r}${realized_pnl:.2f}\n"
            f"ROI: {roi_sign}{roi:.1%}\n"
            f"Win rate: {win_rate:.1%}\n\n"
            f"{prices_updated} price(s) updated · {settled} settled"
        )

    async def send_portfolio_digest(self, stats: dict) -> bool:
        """Send a v2.0 paper portfolio MTM summary via Telegram.

        Args:
            stats: MTM result dict from run_mtm() with keys: prices_updated,
                settled, balance, unrealized_pnl, realized_pnl, win_rate,
                open_count.

        Returns:
            True if the message was sent successfully, False if not configured
            or any failure occurs (exceptions are logged).
        """
        if not self._configured:
            return False
        text = self.format_portfolio_digest(stats)
        try:
            return await self._send_message(text)
        except Exception as exc:  # noqa: BLE001
            logger.warning("send_portfolio_digest failed: %s", exc)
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

    async def send_weekly_calibration(self, calibration_data: dict) -> bool:
        """Send a weekly calibration digest via Telegram.

        Args:
            calibration_data: Dict from CalibrationTracker.export_calibration_data().

        Returns:
            True if the message was sent successfully, False otherwise.
        """
        if not self._configured:
            return False
        text = self.format_weekly_calibration(calibration_data)
        try:
            return await self._send_message(text)
        except Exception as exc:  # noqa: BLE001
            logger.warning("send_weekly_calibration failed: %s", exc)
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
