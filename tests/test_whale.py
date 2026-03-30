"""Unit tests for whale tracker — mocked HTTP, no live network."""

from __future__ import annotations

import datetime
import json
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from scout.analysis.whale import WhaleSignal, WhaleTracker


# ---------------------------------------------------------------------------
# Helpers — updated to match REAL Polymarket Data API shape
#   - timestamp is in SECONDS (int), not milliseconds
#   - size and price are JSON numbers (float), not strings
#   - field is "asset" (not "asset_id")
# ---------------------------------------------------------------------------

def _make_trade(
    proxy_wallet: str,
    side: str,
    size_usd: float = 15_000.0,
    price: float = 0.6,
    token_id: str = "token-abc",
    timestamp: int | None = None,
) -> dict:
    """Build a synthetic trade dict matching the real Data API schema.

    Uses seconds-based timestamps, numeric size/price, and "asset" field
    to match the live Polymarket Data API response shape.
    """
    if timestamp is None:
        # Default: recent enough (now - 1 hour in SECONDS)
        ts_s = int(
            (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=1)).timestamp()
        )
        timestamp = ts_s
    return {
        "proxyWallet": proxy_wallet,
        "side": side,
        "size": size_usd,       # numeric float, not string
        "price": price,         # numeric float, not string
        "asset": token_id,      # "asset", not "asset_id"
        "timestamp": timestamp, # seconds int, not milliseconds
    }


def _old_trade(proxy_wallet: str, side: str) -> dict:
    """Trade that's 48 hours old — outside the default lookback window."""
    ts_s = int(
        (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=48)).timestamp()
    )
    return _make_trade(proxy_wallet, side, timestamp=ts_s)


# ---------------------------------------------------------------------------
# WhaleSignal dataclass
# ---------------------------------------------------------------------------

class TestWhaleSignal:
    def test_fields_exist(self):
        sig = WhaleSignal(
            condition_id="cond-1",
            yes_whale_count=2,
            no_whale_count=0,
            aligned=True,
            direction="YES",
            total_volume_usd=30_000.0,
        )
        assert sig.condition_id == "cond-1"
        assert sig.yes_whale_count == 2
        assert sig.no_whale_count == 0
        assert sig.aligned is True
        assert sig.direction == "YES"
        assert sig.total_volume_usd == 30_000.0


# ---------------------------------------------------------------------------
# aggregate_whale_signal
# ---------------------------------------------------------------------------

class TestAggregateWhaleSignal:
    def setup_method(self):
        self.tracker = WhaleTracker()
        self.cid = "cond-test"

    def test_empty_trades_not_aligned(self):
        sig = self.tracker.aggregate_whale_signal(self.cid, [])
        assert sig.aligned is False
        assert sig.direction is None
        assert sig.yes_whale_count == 0
        assert sig.no_whale_count == 0
        assert sig.total_volume_usd == 0.0

    def test_two_yes_whales_aligned(self):
        trades = [
            _make_trade("wallet-A", "BUY"),
            _make_trade("wallet-B", "BUY"),
        ]
        sig = self.tracker.aggregate_whale_signal(self.cid, trades)
        assert sig.aligned is True
        assert sig.direction == "YES"
        assert sig.yes_whale_count == 2
        assert sig.no_whale_count == 0

    def test_two_no_whales_aligned(self):
        trades = [
            _make_trade("wallet-A", "SELL"),
            _make_trade("wallet-B", "SELL"),
        ]
        sig = self.tracker.aggregate_whale_signal(self.cid, trades)
        assert sig.aligned is True
        assert sig.direction == "NO"
        assert sig.no_whale_count == 2
        assert sig.yes_whale_count == 0

    def test_one_whale_not_aligned(self):
        trades = [_make_trade("wallet-A", "BUY")]
        sig = self.tracker.aggregate_whale_signal(self.cid, trades)
        assert sig.aligned is False
        assert sig.direction is None

    def test_mixed_majority_yes(self):
        trades = [
            _make_trade("wallet-A", "BUY"),
            _make_trade("wallet-B", "BUY"),
            _make_trade("wallet-C", "SELL"),
        ]
        sig = self.tracker.aggregate_whale_signal(self.cid, trades)
        assert sig.aligned is True
        assert sig.direction == "YES"
        assert sig.yes_whale_count == 2
        assert sig.no_whale_count == 1

    def test_same_wallet_multiple_buys_counts_once(self):
        trades = [
            _make_trade("wallet-A", "BUY"),
            _make_trade("wallet-A", "BUY"),
        ]
        sig = self.tracker.aggregate_whale_signal(self.cid, trades)
        # unique wallets: only 1 → not aligned
        assert sig.yes_whale_count == 1
        assert sig.aligned is False

    def test_total_volume_usd_summed(self):
        trades = [
            _make_trade("wallet-A", "BUY", size_usd=20_000.0),
            _make_trade("wallet-B", "BUY", size_usd=15_000.0),
        ]
        sig = self.tracker.aggregate_whale_signal(self.cid, trades)
        assert sig.total_volume_usd == pytest.approx(35_000.0)


# ---------------------------------------------------------------------------
# fetch_whale_trades (mocked HTTP)
# ---------------------------------------------------------------------------

class TestFetchWhaleTrades:
    def _make_response(self, trades: list[dict]) -> httpx.Response:
        return httpx.Response(
            200,
            json=trades,
            request=httpx.Request("GET", "https://data-api.polymarket.com/trades"),
        )

    @pytest.mark.asyncio
    async def test_fetch_returns_list(self):
        trades_payload = [
            _make_trade("wallet-A", "BUY"),
            _make_trade("wallet-B", "SELL"),
        ]
        transport = httpx.MockTransport(
            handler=lambda req: self._make_response(trades_payload)
        )
        client = httpx.AsyncClient(
            base_url="https://data-api.polymarket.com", transport=transport
        )
        tracker = WhaleTracker(http=client)
        result = await tracker.fetch_whale_trades("cond-1")
        assert isinstance(result, list)
        assert len(result) == 2
        await tracker.close()

    @pytest.mark.asyncio
    async def test_old_trades_filtered_out(self):
        trades_payload = [
            _make_trade("wallet-A", "BUY"),   # recent
            _old_trade("wallet-B", "SELL"),   # 48 h old — should be dropped
        ]
        transport = httpx.MockTransport(
            handler=lambda req: self._make_response(trades_payload)
        )
        client = httpx.AsyncClient(
            base_url="https://data-api.polymarket.com", transport=transport
        )
        tracker = WhaleTracker(http=client, lookback_hours=24)
        result = await tracker.fetch_whale_trades("cond-1")
        assert len(result) == 1
        assert result[0]["proxyWallet"] == "wallet-A"
        await tracker.close()

    @pytest.mark.asyncio
    async def test_request_includes_correct_params(self):
        captured: list[httpx.Request] = []

        def handler(req: httpx.Request) -> httpx.Response:
            captured.append(req)
            return httpx.Response(
                200,
                json=[],
                request=req,
            )

        transport = httpx.MockTransport(handler=handler)
        client = httpx.AsyncClient(
            base_url="https://data-api.polymarket.com", transport=transport
        )
        tracker = WhaleTracker(http=client)
        await tracker.fetch_whale_trades("cond-xyz", min_trade_usd=10_000.0)
        await tracker.close()

        assert len(captured) == 1
        req = captured[0]
        assert "market=cond-xyz" in str(req.url)
        assert "filterType=CASH" in str(req.url)
        assert "filterAmount=10000" in str(req.url)


# ---------------------------------------------------------------------------
# persist_whale_trades
# ---------------------------------------------------------------------------

class TestPersistWhaleTrades:
    def test_creates_whale_trade_rows(self):
        trades = [
            _make_trade("wallet-A", "BUY", size_usd=20_000.0, price=0.65, token_id="tok-1"),
            _make_trade("wallet-B", "SELL", size_usd=12_000.0, price=0.35, token_id="tok-2"),
        ]
        session = MagicMock()
        tracker = WhaleTracker()
        tracker.persist_whale_trades(trades, session, condition_id="cond-1")
        assert session.add.call_count == 2

    def test_empty_trades_no_adds(self):
        session = MagicMock()
        tracker = WhaleTracker()
        tracker.persist_whale_trades([], session, condition_id="cond-1")
        session.add.assert_not_called()


# ---------------------------------------------------------------------------
# get_signal convenience method
# ---------------------------------------------------------------------------

class TestGetSignal:
    @pytest.mark.asyncio
    async def test_get_signal_returns_whale_signal(self):
        trades_payload = [
            _make_trade("wallet-A", "BUY"),
            _make_trade("wallet-B", "BUY"),
        ]
        transport = httpx.MockTransport(
            handler=lambda req: httpx.Response(
                200,
                json=trades_payload,
                request=httpx.Request("GET", "https://data-api.polymarket.com/trades"),
            )
        )
        client = httpx.AsyncClient(
            base_url="https://data-api.polymarket.com", transport=transport
        )
        tracker = WhaleTracker(http=client)
        sig = await tracker.get_signal("cond-1")
        assert isinstance(sig, WhaleSignal)
        assert sig.aligned is True
        assert sig.direction == "YES"
        await tracker.close()

    @pytest.mark.asyncio
    async def test_get_signal_persists_when_session_provided(self):
        trades_payload = [_make_trade("wallet-A", "BUY")]
        transport = httpx.MockTransport(
            handler=lambda req: httpx.Response(
                200,
                json=trades_payload,
                request=httpx.Request("GET", "https://data-api.polymarket.com/trades"),
            )
        )
        client = httpx.AsyncClient(
            base_url="https://data-api.polymarket.com", transport=transport
        )
        session = MagicMock()
        tracker = WhaleTracker(http=client)
        await tracker.get_signal("cond-1", session=session)
        # persist should have been called — session.add called at least once
        assert session.add.call_count == 1
        await tracker.close()


# ---------------------------------------------------------------------------
# Bug-fix regression tests (Phase 12 — whale tracker restoration)
# ---------------------------------------------------------------------------

class TestTimestampSecondsBugFix:
    """Regression tests for the timestamp unit mismatch bug (Phase 12).

    The original code multiplied the cutoff by 1000 (treating it as ms),
    but the API returns timestamps in seconds. This caused ALL trades to be
    silently discarded because 1.77e9 (seconds) < 1.77e12 (ms cutoff).
    """

    def _make_response(self, trades: list[dict]) -> httpx.Response:
        return httpx.Response(
            200,
            json=trades,
            request=httpx.Request("GET", "https://data-api.polymarket.com/trades"),
        )

    @pytest.mark.asyncio
    async def test_seconds_timestamp_recent_trade_kept(self):
        """Trade with seconds-based timestamp 1 hour ago must NOT be filtered out."""
        ts_seconds = int(
            (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=1)).timestamp()
        )
        trade = {
            "proxyWallet": "wallet-A",
            "side": "BUY",
            "size": 8000.0,
            "price": 0.7,
            "asset": "tok-1",
            "timestamp": ts_seconds,  # seconds, NOT milliseconds
        }
        transport = httpx.MockTransport(
            handler=lambda req: self._make_response([trade])
        )
        client = httpx.AsyncClient(
            base_url="https://data-api.polymarket.com", transport=transport
        )
        tracker = WhaleTracker(http=client, lookback_hours=24)
        result = await tracker.fetch_whale_trades("cond-1")
        # With the bug: 1.77e9 < 1.77e12 → result would be empty
        # With the fix: comparison is in seconds → result has 1 trade
        assert len(result) == 1, (
            f"Expected 1 trade but got {len(result)}. "
            "Timestamp unit mismatch bug: cutoff must be in seconds, not milliseconds."
        )
        await tracker.close()

    @pytest.mark.asyncio
    async def test_seconds_timestamp_old_trade_filtered(self):
        """Trade with seconds-based timestamp 48 hours ago must be filtered out."""
        ts_seconds = int(
            (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=48)).timestamp()
        )
        trade = {
            "proxyWallet": "wallet-B",
            "side": "SELL",
            "size": 6000.0,
            "price": 0.3,
            "asset": "tok-2",
            "timestamp": ts_seconds,
        }
        transport = httpx.MockTransport(
            handler=lambda req: self._make_response([trade])
        )
        client = httpx.AsyncClient(
            base_url="https://data-api.polymarket.com", transport=transport
        )
        tracker = WhaleTracker(http=client, lookback_hours=24)
        result = await tracker.fetch_whale_trades("cond-1")
        assert len(result) == 0, "48-hour-old trade should be filtered out with 24h lookback"
        await tracker.close()

    @pytest.mark.asyncio
    async def test_default_min_trade_usd_is_5000(self):
        """Default min_trade_usd must be $5,000 (not $10,000)."""
        captured: list[httpx.Request] = []

        def handler(req: httpx.Request) -> httpx.Response:
            captured.append(req)
            return httpx.Response(200, json=[], request=req)

        transport = httpx.MockTransport(handler=handler)
        client = httpx.AsyncClient(
            base_url="https://data-api.polymarket.com", transport=transport
        )
        tracker = WhaleTracker(http=client)
        await tracker.fetch_whale_trades("cond-xyz")  # use default min_trade_usd
        await tracker.close()

        assert len(captured) == 1
        assert "filterAmount=5000" in str(captured[0].url), (
            "Default filterAmount must be 5000 (not 10000). "
            "Lower threshold captures more real whale activity."
        )


class TestAssetFieldBugFix:
    """Regression tests for the asset_id → asset field name bug (Phase 12).

    The original code read trade.get("asset_id", "") but the real API
    returns the field as "asset". This caused all persisted rows to have
    an empty token_id.
    """

    def test_persist_reads_asset_field_not_asset_id(self):
        """persist_whale_trades must populate token_id from 'asset', not 'asset_id'."""
        trade = {
            "proxyWallet": "wallet-A",
            "side": "BUY",
            "size": 8000.0,
            "price": 0.7,
            "asset": "correct-token-id",   # real API field name
            # note: no "asset_id" key — real API doesn't have it
            "timestamp": int(datetime.datetime.now(datetime.timezone.utc).timestamp()),
        }
        added_rows = []
        session = MagicMock()
        session.add.side_effect = added_rows.append

        tracker = WhaleTracker()
        tracker.persist_whale_trades([trade], session, condition_id="cond-1")

        assert len(added_rows) == 1
        row = added_rows[0]
        assert row.token_id == "correct-token-id", (
            f"token_id should be 'correct-token-id' but got '{row.token_id}'. "
            "Bug: code was reading 'asset_id' instead of 'asset'."
        )

    def test_aggregate_handles_numeric_size(self):
        """aggregate_whale_signal must handle numeric (float) size values from real API."""
        trades = [
            {
                "proxyWallet": "wallet-A",
                "side": "BUY",
                "size": 9576.85,   # float, not string
                "price": 0.965,
                "asset": "tok-1",
                "timestamp": int(datetime.datetime.now(datetime.timezone.utc).timestamp()),
            },
            {
                "proxyWallet": "wallet-B",
                "side": "BUY",
                "size": 5432.10,
                "price": 0.97,
                "asset": "tok-1",
                "timestamp": int(datetime.datetime.now(datetime.timezone.utc).timestamp()),
            },
        ]
        tracker = WhaleTracker()
        sig = tracker.aggregate_whale_signal("cond-1", trades)
        assert sig.total_volume_usd == pytest.approx(15_008.95, rel=1e-4)
        assert sig.yes_whale_count == 2
        assert sig.aligned is True
