"""Tests for scout/cli/daily.py — Stage 1 scan uses /events endpoint."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from scout.cli.daily import run_daily_async


@pytest.mark.asyncio
async def test_stage1_uses_fetch_active_markets_via_events():
    """Stage 1 must call fetch_active_markets_via_events (not fetch_active_markets).

    This ensures category data flows in from the /events endpoint rather than
    the /markets endpoint, which strips tag/category fields.

    Note: run_analysis is a deferred import inside run_daily_async, so it must
    be patched at its source module path (scout.analysis.pipeline), not at
    scout.cli.daily.
    """
    with (
        patch("scout.cli.daily.GammaClient") as MockGammaClient,
        patch("scout.cli.daily.ClobClient") as MockClobClient,
        patch("scout.cli.daily.get_session"),
        patch("scout.cli.daily.RulesConfig"),
        patch("scout.analysis.pipeline.run_analysis", new_callable=AsyncMock) as mock_run_analysis,
        patch("scout.cli.daily.deactivate_expired_markets", return_value=0),
        patch("scout.cli.daily.PortfolioManager") as MockPortfolioMgr,
        patch("scout.cli.daily._send_notifications", new_callable=AsyncMock),
        patch("scout.cli.daily._persist_markets", return_value=0),
    ):
        # Configure GammaClient instance
        gamma_instance = MagicMock()
        gamma_instance.fetch_active_markets_via_events = AsyncMock(return_value=[])
        gamma_instance.fetch_active_markets = AsyncMock(return_value=[])
        gamma_instance.close = AsyncMock()
        MockGammaClient.return_value = gamma_instance
        MockGammaClient.filter_markets = MagicMock(return_value=[])

        # Configure run_analysis stub
        mock_run_analysis.return_value = ([], [], {})

        # Configure PortfolioManager stub
        pm_instance = MagicMock()
        pm_instance.mark_to_market = AsyncMock(return_value=0)
        pm_instance.check_resolutions = AsyncMock(return_value=[])
        snapshot = MagicMock()
        snapshot.balance = 200.0
        snapshot.realized_pnl = 0.0
        snapshot.open_positions = 0
        snapshot.roi = 0.0
        snapshot.win_rate = 0.0
        pm_instance.take_snapshot = MagicMock(return_value=snapshot)
        MockPortfolioMgr.return_value = pm_instance

        # Configure ClobClient stub
        clob_instance = MagicMock()
        clob_instance.close = AsyncMock()
        MockClobClient.return_value = clob_instance

        await run_daily_async()

    # Assert the events-based method was called
    gamma_instance.fetch_active_markets_via_events.assert_called_once()
    # Assert the old /markets method was NOT called
    gamma_instance.fetch_active_markets.assert_not_called()
