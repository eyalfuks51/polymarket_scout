"""Unit tests for scout/base_rates.py — historical base rates module."""

from __future__ import annotations

import sqlite3
from dataclasses import fields
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from click.testing import CliRunner

from scout.base_rates import (
    BaseBucket,
    CategoryBaseRate,
    ResolvedMarket,
    _MIN_CATEGORY_BUCKET_SAMPLE,
    _get_db,
    backfill_horizon_prices,
    classify_subcategory,
    collect_resolved_markets,
    compute_base_rate_table,
    get_base_rate,
    get_category_base_rates,
    reconstruct_horizon_prices,
    show_cmd,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_in_memory_db() -> sqlite3.Connection:
    """Create in-memory DB using _get_db (includes all columns + migration)."""
    return _get_db(":memory:")


def _make_legacy_in_memory_db() -> sqlite3.Connection:
    """Create in-memory DB with the OLD schema (no horizon columns) for migration tests."""
    conn = sqlite3.connect(":memory:")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS resolved_markets (
            condition_id TEXT PRIMARY KEY,
            question TEXT NOT NULL,
            final_resolution TEXT NOT NULL,
            last_traded_price REAL NOT NULL,
            category TEXT NOT NULL,
            end_date TEXT,
            collected_at TEXT NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def _insert_market(
    conn: sqlite3.Connection,
    condition_id: str,
    question: str,
    final_resolution: str,
    last_traded_price: float,
    category: str = "politics",
    end_date: str = "2025-01-01T00:00:00",
    collected_at: str = "2025-01-02T00:00:00",
    price_at_1d: float | None = None,
    price_at_7d: float | None = None,
    price_at_14d: float | None = None,
    price_at_30d: float | None = None,
    price_at_60d: float | None = None,
    clob_token_id: str | None = None,
) -> None:
    # Detect whether the connection has the new columns
    cols = {row[1] for row in conn.execute("PRAGMA table_info(resolved_markets)").fetchall()}
    if "price_at_7d" in cols:
        conn.execute(
            """
            INSERT OR IGNORE INTO resolved_markets
            (condition_id, question, final_resolution, last_traded_price, category,
             end_date, collected_at, clob_token_id, price_at_1d, price_at_7d, price_at_14d,
             price_at_30d, price_at_60d)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (condition_id, question, final_resolution, last_traded_price, category,
             end_date, collected_at, clob_token_id, price_at_1d, price_at_7d, price_at_14d,
             price_at_30d, price_at_60d),
        )
    else:
        conn.execute(
            """
            INSERT OR IGNORE INTO resolved_markets
            (condition_id, question, final_resolution, last_traded_price, category, end_date, collected_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (condition_id, question, final_resolution, last_traded_price, category, end_date, collected_at),
        )
    conn.commit()


# ---------------------------------------------------------------------------
# ResolvedMarket dataclass
# ---------------------------------------------------------------------------

class TestResolvedMarketDataclass:
    def test_has_required_fields(self) -> None:
        field_names = {f.name for f in fields(ResolvedMarket)}
        assert "condition_id" in field_names
        assert "question" in field_names
        assert "final_resolution" in field_names
        assert "last_traded_price" in field_names
        assert "category" in field_names
        assert "end_date" in field_names
        assert "collected_at" in field_names

    def test_field_types(self) -> None:
        import typing
        hints = typing.get_type_hints(ResolvedMarket)
        assert hints["condition_id"] == str
        assert hints["question"] == str
        assert hints["final_resolution"] == str
        assert hints["last_traded_price"] == float
        assert hints["category"] == str

    def test_instantiation(self) -> None:
        rm = ResolvedMarket(
            condition_id="abc123",
            question="Will X happen?",
            final_resolution="YES",
            last_traded_price=0.75,
            category="politics",
            end_date="2025-01-01T00:00:00",
            collected_at="2025-01-02T00:00:00",
        )
        assert rm.condition_id == "abc123"
        assert rm.final_resolution == "YES"
        assert rm.last_traded_price == 0.75


# ---------------------------------------------------------------------------
# SQLite setup
# ---------------------------------------------------------------------------

class TestGetDb:
    def test_creates_table_on_first_use(self, tmp_path) -> None:
        db_path = str(tmp_path / "test_calibration.db")
        conn = _get_db(db_path=db_path)
        cursor = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='resolved_markets'"
        )
        assert cursor.fetchone() is not None
        conn.close()

    def test_wal_mode_enabled(self, tmp_path) -> None:
        db_path = str(tmp_path / "test_calibration.db")
        conn = _get_db(db_path=db_path)
        cursor = conn.execute("PRAGMA journal_mode")
        mode = cursor.fetchone()[0]
        assert mode == "wal"
        conn.close()


# ---------------------------------------------------------------------------
# collect_resolved_markets
# ---------------------------------------------------------------------------

MOCK_GAMMA_RESPONSE_POLITICS = [
    {
        "conditionId": "cond_001",
        "question": "Will Democrat win 2024?",
        "category": "politics",
        "active": False,
        "closed": True,
        "winnerOutcome": "No",
        "outcomePrices": '["0.72", "0.28"]',
        "outcomes": '["Yes", "No"]',
        "clobTokenIds": '["tok1", "tok2"]',
        "endDate": "2025-01-01T00:00:00Z",
        "volume24hr": 0.0,
        "liquidityNum": 0.0,
    },
    {
        "conditionId": "cond_002",
        "question": "Will NATO expand in 2024?",
        "category": "geopolitics",
        "active": False,
        "closed": True,
        "winnerOutcome": "Yes",
        "outcomePrices": '["0.65", "0.35"]',
        "outcomes": '["Yes", "No"]',
        "clobTokenIds": '["tok3", "tok4"]',
        "endDate": "2025-01-02T00:00:00Z",
        "volume24hr": 0.0,
        "liquidityNum": 0.0,
    },
]

MOCK_GAMMA_RESPONSE_OTHER = [
    {
        "conditionId": "cond_003",
        "question": "Will BTC hit 100k?",
        "category": "crypto",
        "active": False,
        "closed": True,
        "winnerOutcome": "Yes",
        "outcomePrices": '["0.80", "0.20"]',
        "outcomes": '["Yes", "No"]',
        "clobTokenIds": '["tok5", "tok6"]',
        "endDate": "2025-02-01T00:00:00Z",
        "volume24hr": 0.0,
        "liquidityNum": 0.0,
    }
]


class TestCollectResolvedMarkets:
    @pytest.mark.asyncio
    async def test_stores_politics_markets(self, tmp_path) -> None:
        db_path = str(tmp_path / "test_calibration.db")

        with patch("scout.base_rates._fetch_resolved_page") as mock_fetch:
            # Return politics markets on page 0, None on page 1 to signal end of pagination
            from scout.models import Market
            page0_markets = [
                Market.model_validate({**m, "winning_outcome": m.get("winnerOutcome")})
                for m in MOCK_GAMMA_RESPONSE_POLITICS
            ]

            mock_fetch.side_effect = [page0_markets, None]

            count = await collect_resolved_markets(db_path=db_path, max_pages=10)

        assert count == 2
        conn = sqlite3.connect(db_path)
        rows = conn.execute("SELECT condition_id FROM resolved_markets").fetchall()
        conn.close()
        assert len(rows) == 2

    @pytest.mark.asyncio
    async def test_skips_non_politics_categories(self, tmp_path) -> None:
        db_path = str(tmp_path / "test_calibration.db")

        with patch("scout.base_rates._fetch_resolved_page") as mock_fetch:
            from scout.models import Market
            # _fetch_resolved_page already filters politics internally,
            # but for this test we simulate it returning non-politics markets
            # by providing Market objects without winning_outcome
            page0_markets = [
                Market.model_validate({**m, "winning_outcome": None})
                for m in MOCK_GAMMA_RESPONSE_OTHER
            ]
            mock_fetch.side_effect = [page0_markets, None]

            count = await collect_resolved_markets(db_path=db_path, max_pages=10)

        assert count == 0

    @pytest.mark.asyncio
    async def test_skips_markets_without_winning_outcome(self, tmp_path) -> None:
        db_path = str(tmp_path / "test_calibration.db")

        with patch("scout.base_rates._fetch_resolved_page") as mock_fetch:
            from scout.models import Market
            # Market with no winning_outcome (winning_outcome=None means unresolved)
            page0_markets = [
                Market.model_validate({
                    **MOCK_GAMMA_RESPONSE_POLITICS[0],
                    "conditionId": "cond_unresolved",
                    "winning_outcome": None,
                })
            ]
            mock_fetch.side_effect = [page0_markets, None]

            count = await collect_resolved_markets(db_path=db_path, max_pages=10)

        assert count == 0

    @pytest.mark.asyncio
    async def test_idempotent_duplicate_inserts(self, tmp_path) -> None:
        """Running collect twice does not duplicate rows."""
        db_path = str(tmp_path / "test_calibration.db")

        with patch("scout.base_rates._fetch_resolved_page") as mock_fetch:
            from scout.models import Market
            page0_markets = [
                Market.model_validate({**m, "winning_outcome": m.get("winnerOutcome")})
                for m in MOCK_GAMMA_RESPONSE_POLITICS
            ]
            # Run 1: politics markets + None stop; Run 2: same + None stop
            mock_fetch.side_effect = [page0_markets, None, page0_markets, None]

            count1 = await collect_resolved_markets(db_path=db_path, max_pages=10)
            count2 = await collect_resolved_markets(db_path=db_path, max_pages=10)

        assert count1 == 2
        assert count2 == 0  # duplicates silently skipped

        conn = sqlite3.connect(db_path)
        rows = conn.execute("SELECT condition_id FROM resolved_markets").fetchall()
        conn.close()
        assert len(rows) == 2


# ---------------------------------------------------------------------------
# _fetch_resolved_page
# ---------------------------------------------------------------------------

MOCK_EVENTS_RESPONSE = [
    {
        "id": "evt_001",
        "title": "2024 US Election Winner",
        "category": "US-current-affairs",
        "tags": [{"id": "1", "label": "Politics", "slug": "politics"}],
        "closed": True,
        "markets": [
            {
                "conditionId": "cond_001",
                "question": "Will Democrat win 2024?",
                "category": "US-current-affairs",
                "active": False,
                "closed": True,
                "outcomePrices": '["0.01", "0.99"]',
                "outcomes": '["Yes", "No"]',
                "clobTokenIds": '["tok1", "tok2"]',
                "endDate": "2025-01-01T00:00:00Z",
                "volume24hr": 0.0,
                "liquidityNum": 0.0,
                "lastTradePrice": 0.15,
            }
        ],
    },
    {
        "id": "evt_002",
        "title": "NATO Expansion 2024",
        "category": "Global Politics",
        "tags": [{"id": "2", "label": "global politics", "slug": "global-politics"}],
        "closed": True,
        "markets": [
            {
                "conditionId": "cond_002",
                "question": "Will NATO expand in 2024?",
                "category": "Global Politics",
                "active": False,
                "closed": True,
                "outcomePrices": '["0.99", "0.01"]',
                "outcomes": '["Yes", "No"]',
                "clobTokenIds": '["tok3", "tok4"]',
                "endDate": "2025-01-02T00:00:00Z",
                "volume24hr": 0.0,
                "liquidityNum": 0.0,
                "lastTradePrice": 0.72,
            }
        ],
    },
    {
        "id": "evt_003",
        "title": "BTC Price 2024",
        "category": "Crypto",
        "tags": [{"id": "3", "label": "Crypto", "slug": "crypto"}],
        "closed": True,
        "markets": [
            {
                "conditionId": "cond_003",
                "question": "Will BTC hit 100k?",
                "category": "Crypto",
                "active": False,
                "closed": True,
                "outcomePrices": '["0.99", "0.01"]',
                "outcomes": '["Yes", "No"]',
                "clobTokenIds": '["tok5", "tok6"]',
                "endDate": "2025-02-01T00:00:00Z",
                "volume24hr": 0.0,
                "liquidityNum": 0.0,
                "lastTradePrice": 0.80,
            }
        ],
    },
]


class TestFetchResolvedPage:
    @pytest.mark.asyncio
    async def test_returns_market_objects(self) -> None:
        from scout.base_rates import _fetch_resolved_page

        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_response.json = MagicMock(return_value=MOCK_EVENTS_RESPONSE)

        mock_http = AsyncMock()
        mock_http.get = AsyncMock(return_value=mock_response)

        from scout.models import Market
        result = await _fetch_resolved_page(mock_http, offset=0)

        # Should return only the 2 politics/geopolitics markets (not crypto)
        assert isinstance(result, list)
        assert len(result) == 2
        assert all(isinstance(m, Market) for m in result)

    @pytest.mark.asyncio
    async def test_filters_out_non_politics_events(self) -> None:
        from scout.base_rates import _fetch_resolved_page

        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        # Only crypto event
        crypto_only = [MOCK_EVENTS_RESPONSE[2]]
        mock_response.json = MagicMock(return_value=crypto_only)

        mock_http = AsyncMock()
        mock_http.get = AsyncMock(return_value=mock_response)

        result = await _fetch_resolved_page(mock_http, offset=0)
        assert len(result) == 0

    @pytest.mark.asyncio
    async def test_calls_events_endpoint_with_closed_true(self) -> None:
        from scout.base_rates import _fetch_resolved_page

        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_response.json = MagicMock(return_value=[])

        mock_http = AsyncMock()
        mock_http.get = AsyncMock(return_value=mock_response)

        await _fetch_resolved_page(mock_http, offset=0)

        call_kwargs = mock_http.get.call_args
        url = call_kwargs[0][0] if call_kwargs[0] else str(call_kwargs)
        params = call_kwargs[1].get("params", {})
        assert "events" in url
        assert "closed" in params


# ---------------------------------------------------------------------------
# BaseBucket dataclass
# ---------------------------------------------------------------------------

class TestBaseBucketDataclass:
    def test_has_required_fields(self) -> None:
        field_names = {f.name for f in fields(BaseBucket)}
        assert "lower" in field_names
        assert "upper" in field_names
        assert "label" in field_names
        assert "count" in field_names
        assert "yes_count" in field_names
        assert "yes_rate" in field_names

    def test_instantiation(self) -> None:
        bucket = BaseBucket(
            lower=60,
            upper=70,
            label="60-70%",
            count=10,
            yes_count=7,
            yes_rate=0.7,
        )
        assert bucket.lower == 60
        assert bucket.upper == 70
        assert bucket.yes_rate == 0.7


# ---------------------------------------------------------------------------
# compute_base_rate_table
# ---------------------------------------------------------------------------

class TestComputeBaseRateTable:
    def test_returns_eight_buckets(self) -> None:
        conn = _make_in_memory_db()
        buckets = compute_base_rate_table(conn=conn)
        assert len(buckets) == 8

    def test_buckets_sorted_by_lower(self) -> None:
        conn = _make_in_memory_db()
        buckets = compute_base_rate_table(conn=conn)
        lowers = [b.lower for b in buckets]
        assert lowers == sorted(lowers)
        assert lowers[0] == 10
        assert lowers[-1] == 80

    def test_empty_db_buckets_have_zero_count(self) -> None:
        conn = _make_in_memory_db()
        buckets = compute_base_rate_table(conn=conn)
        for b in buckets:
            assert b.count == 0
            assert b.yes_rate is None

    def test_correct_yes_rate_computation(self) -> None:
        conn = _make_in_memory_db()
        # 4 YES, 1 NO in 60-70% bucket
        for i in range(4):
            _insert_market(conn, f"cond_{i}", f"Q{i}", "YES", 0.65)
        _insert_market(conn, "cond_4", "Q4", "NO", 0.65)

        buckets = compute_base_rate_table(conn=conn)
        bucket_60 = next(b for b in buckets if b.lower == 60)
        assert bucket_60.count == 5
        assert bucket_60.yes_count == 4
        assert abs(bucket_60.yes_rate - 0.8) < 0.001

    def test_markets_outside_10_90_excluded(self) -> None:
        conn = _make_in_memory_db()
        _insert_market(conn, "cond_low", "Q_low", "YES", 0.05)  # < 10%
        _insert_market(conn, "cond_high", "Q_high", "YES", 0.95)  # >= 90%

        buckets = compute_base_rate_table(conn=conn)
        total_count = sum(b.count for b in buckets)
        assert total_count == 0

    def test_empty_buckets_in_table(self) -> None:
        conn = _make_in_memory_db()
        # Only put data in one bucket
        _insert_market(conn, "cond_1", "Q1", "YES", 0.25)

        buckets = compute_base_rate_table(conn=conn)
        empty_buckets = [b for b in buckets if b.count == 0]
        assert len(empty_buckets) == 7  # 7 of 8 should be empty

    def test_price_boundary_30_goes_to_30_40_bucket(self) -> None:
        conn = _make_in_memory_db()
        _insert_market(conn, "cond_1", "Q1", "YES", 0.30)

        buckets = compute_base_rate_table(conn=conn)
        bucket_30 = next(b for b in buckets if b.lower == 30)
        assert bucket_30.count == 1

    def test_multiple_buckets_populated(self) -> None:
        conn = _make_in_memory_db()
        _insert_market(conn, "cond_1", "Q1", "YES", 0.15)  # 10-20
        _insert_market(conn, "cond_2", "Q2", "NO", 0.45)   # 40-50
        _insert_market(conn, "cond_3", "Q3", "YES", 0.75)  # 70-80

        buckets = compute_base_rate_table(conn=conn)
        bucket_10 = next(b for b in buckets if b.lower == 10)
        bucket_40 = next(b for b in buckets if b.lower == 40)
        bucket_70 = next(b for b in buckets if b.lower == 70)

        assert bucket_10.count == 1 and bucket_10.yes_rate == 1.0
        assert bucket_40.count == 1 and bucket_40.yes_rate == 0.0
        assert bucket_70.count == 1 and bucket_70.yes_rate == 1.0


# ---------------------------------------------------------------------------
# get_base_rate
# ---------------------------------------------------------------------------

class TestGetBaseRate:
    def test_returns_correct_rate_and_count(self) -> None:
        conn = _make_in_memory_db()
        for i in range(3):
            _insert_market(conn, f"cond_{i}", f"Q{i}", "YES", 0.65)

        rate, count, _source = get_base_rate(0.65, conn=conn)
        assert count == 3
        assert rate == 1.0

    def test_returns_none_for_empty_bucket(self) -> None:
        conn = _make_in_memory_db()
        rate, count, _source = get_base_rate(0.65, conn=conn)
        assert rate is None
        assert count == 0

    def test_returns_none_outside_10_90_range(self) -> None:
        conn = _make_in_memory_db()
        # Even if there's data, price below 10% is out of range
        rate, count, _source = get_base_rate(0.05, conn=conn)
        assert rate is None
        assert count == 0

        rate, count, _source = get_base_rate(0.95, conn=conn)
        assert rate is None
        assert count == 0

    def test_boundary_price_0_10_excluded(self) -> None:
        conn = _make_in_memory_db()
        rate, count, _source = get_base_rate(0.10, conn=conn)
        # 0.10 maps to bucket lower=10 which IS in range (10-20)
        assert count == 0  # No data, but valid bucket

    def test_mixed_yes_no(self) -> None:
        conn = _make_in_memory_db()
        _insert_market(conn, "cond_1", "Q1", "YES", 0.55)
        _insert_market(conn, "cond_2", "Q2", "NO", 0.55)
        _insert_market(conn, "cond_3", "Q3", "YES", 0.55)

        rate, count, _source = get_base_rate(0.55, conn=conn)
        assert count == 3
        assert abs(rate - 2 / 3) < 0.001


# ---------------------------------------------------------------------------
# Multi-horizon DB schema and migration
# ---------------------------------------------------------------------------

class TestMultiHorizonSchema:
    def test_get_db_creates_horizon_columns(self) -> None:
        """_get_db on :memory: creates all four horizon price columns."""
        conn = _get_db(":memory:")
        col_names = {row[1] for row in conn.execute("PRAGMA table_info(resolved_markets)").fetchall()}
        assert "price_at_1d" in col_names
        assert "price_at_7d" in col_names
        assert "price_at_14d" in col_names
        assert "price_at_30d" in col_names
        assert "price_at_60d" in col_names
        assert "clob_token_id" in col_names
        conn.close()

    def test_get_db_creates_market_snapshots_table(self) -> None:
        """_get_db creates the market_snapshots table for forward-looking data."""
        conn = _get_db(":memory:")
        cursor = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='market_snapshots'"
        )
        assert cursor.fetchone() is not None
        conn.close()

    def test_migration_adds_columns_to_existing_db(self, tmp_path) -> None:
        """Running _get_db on a DB with old schema adds new columns without data loss."""
        db_path = str(tmp_path / "legacy.db")
        # Create DB with legacy schema (no horizon columns)
        legacy_conn = sqlite3.connect(db_path)
        legacy_conn.execute(
            """
            CREATE TABLE resolved_markets (
                condition_id TEXT PRIMARY KEY,
                question TEXT NOT NULL,
                final_resolution TEXT NOT NULL,
                last_traded_price REAL NOT NULL,
                category TEXT NOT NULL,
                end_date TEXT,
                collected_at TEXT NOT NULL
            )
            """
        )
        legacy_conn.execute(
            "INSERT INTO resolved_markets VALUES ('cond1', 'Q1', 'YES', 0.65, 'politics', "
            "'2025-01-01', '2025-01-02')"
        )
        legacy_conn.commit()
        legacy_conn.close()

        # Run _get_db — should migrate without error
        conn = _get_db(db_path=db_path)
        col_names = {row[1] for row in conn.execute("PRAGMA table_info(resolved_markets)").fetchall()}
        assert "price_at_7d" in col_names
        assert "price_at_14d" in col_names
        assert "price_at_30d" in col_names
        assert "price_at_60d" in col_names

        # Existing data preserved
        row = conn.execute("SELECT last_traded_price FROM resolved_markets WHERE condition_id='cond1'").fetchone()
        assert row is not None
        assert abs(row[0] - 0.65) < 0.001
        conn.close()

    def test_migration_is_idempotent(self, tmp_path) -> None:
        """Calling _get_db twice on the same DB does not error or duplicate columns."""
        db_path = str(tmp_path / "test.db")
        conn1 = _get_db(db_path=db_path)
        conn1.close()
        conn2 = _get_db(db_path=db_path)  # Should not raise
        col_names = [row[1] for row in conn2.execute("PRAGMA table_info(resolved_markets)").fetchall()]
        # No duplicate columns
        assert len(col_names) == len(set(col_names))
        assert "price_at_7d" in col_names
        conn2.close()


# ---------------------------------------------------------------------------
# Multi-horizon storage and retrieval
# ---------------------------------------------------------------------------

class TestHorizonPriceStorage:
    def test_insert_and_retrieve_horizon_prices(self) -> None:
        """Horizon prices stored in DB are retrievable."""
        conn = _make_in_memory_db()
        _insert_market(
            conn, "cond_h", "Horizon Q", "YES", 0.65,
            price_at_7d=0.62,
            price_at_14d=0.60,
            price_at_30d=0.55,
            price_at_60d=0.50,
        )
        row = conn.execute(
            "SELECT price_at_7d, price_at_14d, price_at_30d, price_at_60d "
            "FROM resolved_markets WHERE condition_id='cond_h'"
        ).fetchone()
        assert row is not None
        assert abs(row[0] - 0.62) < 0.001
        assert abs(row[1] - 0.60) < 0.001
        assert abs(row[2] - 0.55) < 0.001
        assert abs(row[3] - 0.50) < 0.001

    def test_null_horizon_prices_stored_as_null(self) -> None:
        """Markets without horizon data store NULL (not 0.0)."""
        conn = _make_in_memory_db()
        _insert_market(conn, "cond_null", "Null Q", "YES", 0.65)
        row = conn.execute(
            "SELECT price_at_7d, price_at_14d, price_at_30d, price_at_60d "
            "FROM resolved_markets WHERE condition_id='cond_null'"
        ).fetchone()
        assert row is not None
        assert row[0] is None
        assert row[1] is None
        assert row[2] is None
        assert row[3] is None


# ---------------------------------------------------------------------------
# Horizon-aware calibration functions
# ---------------------------------------------------------------------------

class TestComputeBaseRateTableHorizon:
    def test_horizon_none_uses_last_traded_price(self) -> None:
        """horizon=None is backwards compatible — uses last_traded_price."""
        conn = _make_in_memory_db()
        _insert_market(conn, "cond_1", "Q1", "YES", 0.65, price_at_14d=0.40)
        buckets = compute_base_rate_table(conn=conn, horizon=None)
        bucket_60 = next(b for b in buckets if b.lower == 60)
        assert bucket_60.count == 1  # Based on last_traded_price=0.65

    def test_horizon_14_uses_price_at_14d_column(self) -> None:
        """horizon=14 uses price_at_14d column, not last_traded_price."""
        conn = _make_in_memory_db()
        # Market with last_traded_price in 60-70% but price_at_14d in 40-50%
        _insert_market(conn, "cond_1", "Q1", "YES", 0.65, price_at_14d=0.45)
        buckets_last = compute_base_rate_table(conn=conn, horizon=None)
        buckets_14 = compute_base_rate_table(conn=conn, horizon=14)

        bucket_60_last = next(b for b in buckets_last if b.lower == 60)
        bucket_40_14 = next(b for b in buckets_14 if b.lower == 40)
        bucket_60_14 = next(b for b in buckets_14 if b.lower == 60)

        assert bucket_60_last.count == 1   # last_traded_price=0.65 goes in 60-70
        assert bucket_40_14.count == 1     # price_at_14d=0.45 goes in 40-50
        assert bucket_60_14.count == 0     # no 14d prices in 60-70

    def test_horizon_7_uses_price_at_7d_column(self) -> None:
        conn = _make_in_memory_db()
        _insert_market(conn, "cond_1", "Q1", "YES", 0.30, price_at_7d=0.75)
        buckets = compute_base_rate_table(conn=conn, horizon=7)
        bucket_70 = next(b for b in buckets if b.lower == 70)
        bucket_30 = next(b for b in buckets if b.lower == 30)
        assert bucket_70.count == 1  # price_at_7d=0.75 in 70-80
        assert bucket_30.count == 0

    def test_horizon_30_uses_price_at_30d_column(self) -> None:
        conn = _make_in_memory_db()
        _insert_market(conn, "cond_1", "Q1", "NO", 0.80, price_at_30d=0.25)
        buckets = compute_base_rate_table(conn=conn, horizon=30)
        bucket_20 = next(b for b in buckets if b.lower == 20)
        assert bucket_20.count == 1
        assert bucket_20.yes_rate == 0.0  # Resolution is NO

    def test_horizon_60_uses_price_at_60d_column(self) -> None:
        conn = _make_in_memory_db()
        _insert_market(conn, "cond_1", "Q1", "YES", 0.80, price_at_60d=0.55)
        buckets = compute_base_rate_table(conn=conn, horizon=60)
        bucket_50 = next(b for b in buckets if b.lower == 50)
        assert bucket_50.count == 1
        assert bucket_50.yes_rate == 1.0

    def test_null_horizon_prices_excluded_from_horizon_calibration(self) -> None:
        """Markets with NULL price_at_14d are excluded when horizon=14."""
        conn = _make_in_memory_db()
        # Market WITH 14d price
        _insert_market(conn, "cond_1", "Q1", "YES", 0.65, price_at_14d=0.62)
        # Market WITHOUT 14d price (NULL)
        _insert_market(conn, "cond_2", "Q2", "YES", 0.65)

        buckets_none = compute_base_rate_table(conn=conn, horizon=None)
        buckets_14 = compute_base_rate_table(conn=conn, horizon=14)

        total_none = sum(b.count for b in buckets_none)
        total_14 = sum(b.count for b in buckets_14)

        assert total_none == 2  # Both markets for last_traded_price
        assert total_14 == 1   # Only market with price_at_14d

    def test_horizon_1_uses_price_at_1d_column(self) -> None:
        """horizon=1 uses price_at_1d column for calibration."""
        conn = _make_in_memory_db()
        _insert_market(
            conn, "cond_1d", "Q 1d", "YES", 1.0,
            price_at_1d=0.65,
        )
        buckets = compute_base_rate_table(conn=conn, horizon=1)
        bucket_60 = next(b for b in buckets if b.lower == 60)
        assert bucket_60.count == 1  # price_at_1d=0.65 in 60-70

        # horizon=None also uses price_at_1d via COALESCE
        buckets_default = compute_base_rate_table(conn=conn, horizon=None)
        bucket_60_default = next(b for b in buckets_default if b.lower == 60)
        assert bucket_60_default.count == 1

    def test_default_horizon_prefers_price_at_1d_over_settlement_price(self) -> None:
        """horizon=None uses COALESCE(price_at_1d, last_traded_price), preferring 1d."""
        conn = _make_in_memory_db()
        _insert_market(
            conn, "cond_settle", "Q settle", "YES", 1.0,
            price_at_1d=0.45,
        )
        buckets = compute_base_rate_table(conn=conn, horizon=None)
        bucket_40 = next(b for b in buckets if b.lower == 40)
        assert bucket_40.count == 1  # COALESCE picks 0.45, not 1.0

    def test_default_horizon_falls_back_to_last_traded_when_1d_null(self) -> None:
        """When price_at_1d is NULL, horizon=None falls back to last_traded_price."""
        conn = _make_in_memory_db()
        _insert_market(
            conn, "cond_fallback", "Q fallback", "YES", 0.65,
            price_at_1d=None,
        )
        buckets = compute_base_rate_table(conn=conn, horizon=None)
        bucket_60 = next(b for b in buckets if b.lower == 60)
        assert bucket_60.count == 1  # Falls back to last_traded_price=0.65

    def test_invalid_horizon_raises_value_error(self) -> None:
        conn = _make_in_memory_db()
        with pytest.raises(ValueError, match="Invalid horizon"):
            compute_base_rate_table(conn=conn, horizon=15)


class TestGetBaseRateHorizon:
    def test_horizon_14_returns_correct_bucket(self) -> None:
        conn = _make_in_memory_db()
        for i in range(3):
            _insert_market(conn, f"cond_{i}", f"Q{i}", "YES", 0.80, price_at_14d=0.65)

        rate, count, _source = get_base_rate(0.65, conn=conn, horizon=14)
        assert count == 3
        assert rate == 1.0

    def test_horizon_30_returns_correct_bucket(self) -> None:
        conn = _make_in_memory_db()
        _insert_market(conn, "c1", "Q1", "YES", 0.80, price_at_30d=0.65)
        _insert_market(conn, "c2", "Q2", "NO", 0.80, price_at_30d=0.65)

        rate, count, _source = get_base_rate(0.65, conn=conn, horizon=30)
        assert count == 2
        assert abs(rate - 0.5) < 0.001

    def test_horizon_none_backwards_compat(self) -> None:
        """horizon=None returns same result as calling without horizon arg."""
        conn = _make_in_memory_db()
        _insert_market(conn, "cond_1", "Q1", "YES", 0.65)

        rate_default, count_default, _s1 = get_base_rate(0.65, conn=conn)
        rate_none, count_none, _s2 = get_base_rate(0.65, conn=conn, horizon=None)

        assert rate_default == rate_none
        assert count_default == count_none

    def test_horizon_returns_none_for_out_of_range_price(self) -> None:
        conn = _make_in_memory_db()
        rate, count, _source = get_base_rate(0.05, conn=conn, horizon=14)
        assert rate is None
        assert count == 0

    def test_horizon_empty_bucket_falls_back_to_category(self) -> None:
        conn = _make_in_memory_db()
        # Only data in 14d horizon for 40-50 bucket, not 60-70
        _insert_market(conn, "c1", "Q1", "YES", 0.80, price_at_14d=0.45)
        rate, count, source = get_base_rate(0.65, conn=conn, horizon=14)
        # Falls back to category rate (1 market, all YES)
        assert rate is not None
        assert source == "category"


# ---------------------------------------------------------------------------
# Backfill horizon prices
# ---------------------------------------------------------------------------

class TestBackfillHorizonPrices:
    @pytest.mark.asyncio
    async def test_backfill_updates_null_horizon_rows(self) -> None:
        """backfill_horizon_prices fetches and updates markets with missing horizon data."""
        conn = _make_in_memory_db()
        # Insert market with clob_token_id and end_date but no horizon prices
        _insert_market(
            conn, "cond_bf", "Backfill Q", "YES", 0.65,
            clob_token_id="tok_abc123",
            end_date="2025-06-01T00:00:00",
        )

        # Mock the CLOB API responses for each horizon fetch
        mock_price_resp = {"history": [{"t": 1700000000, "p": 0.63}]}

        with patch("scout.base_rates._fetch_horizon_price", return_value=0.63) as mock_fetch:
            updated = await backfill_horizon_prices(conn=conn)

        assert updated == 1
        row = conn.execute(
            "SELECT price_at_7d, price_at_14d, price_at_30d, price_at_60d "
            "FROM resolved_markets WHERE condition_id='cond_bf'"
        ).fetchone()
        assert row is not None
        assert abs(row[0] - 0.63) < 0.001  # price_at_7d
        assert abs(row[1] - 0.63) < 0.001  # price_at_14d

    @pytest.mark.asyncio
    async def test_backfill_skips_markets_without_token_id(self) -> None:
        """Markets without clob_token_id are skipped by backfill."""
        conn = _make_in_memory_db()
        _insert_market(conn, "cond_no_tok", "No Token Q", "YES", 0.65,
                       end_date="2025-06-01T00:00:00")

        updated = await backfill_horizon_prices(conn=conn)
        assert updated == 0

    @pytest.mark.asyncio
    async def test_backfill_returns_zero_when_nothing_to_update(self) -> None:
        """backfill returns 0 when all markets already have horizon prices."""
        conn = _make_in_memory_db()
        _insert_market(
            conn, "cond_full", "Full Q", "YES", 0.65,
            clob_token_id="tok_xyz",
            end_date="2025-06-01T00:00:00",
            price_at_1d=0.63,
            price_at_7d=0.60,
            price_at_14d=0.58,
            price_at_30d=0.55,
            price_at_60d=0.50,
        )
        updated = await backfill_horizon_prices(conn=conn)
        assert updated == 0


# ---------------------------------------------------------------------------
# classify_subcategory
# ---------------------------------------------------------------------------

class TestClassifySubcategory:
    def test_elections(self) -> None:
        assert classify_subcategory("Will Trump win the 2024 election?") == "elections"
        assert classify_subcategory("Who will be the Republican nominee?") == "elections"

    def test_conflict(self) -> None:
        assert classify_subcategory("Will NATO invoke Article 5?") == "conflict"
        assert classify_subcategory("US military strike on Iran?") == "conflict"

    def test_leadership(self) -> None:
        assert classify_subcategory("Will Biden resign before 2025?") == "leadership"
        assert classify_subcategory("Trump cabinet member out by March?") == "leadership"

    def test_other(self) -> None:
        assert classify_subcategory("Will Bitcoin hit $100K?") == "other"
        assert classify_subcategory("GDP growth above 3%?") == "other"


# ---------------------------------------------------------------------------
# get_category_base_rates
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Category-filtered base rate table — CALS-01, CALS-02
# ---------------------------------------------------------------------------

class TestCategoryFilteredTable:
    def test_category_filter_isolates_rows(self) -> None:
        """compute_base_rate_table(category='electoral-politics') returns only rows for that category."""
        conn = _make_in_memory_db()
        # 25 YES rows in 60-70% bucket for electoral-politics
        for i in range(25):
            _insert_market(
                conn, f"ep_{i}", f"Q_ep_{i}", "YES", 0.65,
                category="electoral-politics",
            )
        # 10 NO rows in 60-70% bucket for sports
        for i in range(10):
            _insert_market(
                conn, f"sp_{i}", f"Q_sp_{i}", "NO", 0.65,
                category="sports",
            )

        buckets = compute_base_rate_table(conn=conn, category="electoral-politics")
        bucket_60 = next(b for b in buckets if b.lower == 60)
        assert bucket_60.count == 25
        assert bucket_60.yes_count == 25
        assert bucket_60.yes_rate == 1.0

    def test_category_none_returns_all_rows(self) -> None:
        """compute_base_rate_table(category=None) returns all rows regardless of category."""
        conn = _make_in_memory_db()
        for i in range(25):
            _insert_market(
                conn, f"ep_{i}", f"Q_ep_{i}", "YES", 0.65,
                category="electoral-politics",
            )
        for i in range(10):
            _insert_market(
                conn, f"sp_{i}", f"Q_sp_{i}", "NO", 0.65,
                category="sports",
            )

        buckets = compute_base_rate_table(conn=conn, category=None)
        bucket_60 = next(b for b in buckets if b.lower == 60)
        assert bucket_60.count == 35

    def test_unknown_category_returns_zero_counts(self) -> None:
        """compute_base_rate_table(category='nonexistent-slug') returns 8 buckets all count=0."""
        conn = _make_in_memory_db()
        # Insert some data for a different category
        for i in range(5):
            _insert_market(conn, f"c_{i}", f"Q_{i}", "YES", 0.65, category="politics")

        buckets = compute_base_rate_table(conn=conn, category="nonexistent-slug")
        assert len(buckets) == 8
        for b in buckets:
            assert b.count == 0
            assert b.yes_rate is None


class TestGetBaseRateCategoryParam:
    def test_category_bucket_sufficient_uses_category_rate(self) -> None:
        """25 YES rows for category='electoral-politics' in 60-70% bucket -> uses category rate, source='bucket'."""
        conn = _make_in_memory_db()
        for i in range(25):
            _insert_market(
                conn, f"ep_{i}", f"Q_{i}", "YES", 0.65,
                category="electoral-politics",
            )

        rate, count, source = get_base_rate(0.65, conn=conn, category="electoral-politics")
        assert rate == pytest.approx(1.0)
        assert count == 25
        assert source == "bucket"

    def test_category_bucket_insufficient_falls_back_to_global(self) -> None:
        """5 rows for electoral-politics, 15 global rows -> falls back to global bucket, source='global_fallback'."""
        conn = _make_in_memory_db()
        # 5 rows for electoral-politics in 60-70% bucket (below 20-sample threshold)
        for i in range(5):
            _insert_market(
                conn, f"ep_{i}", f"Q_ep_{i}", "YES", 0.65,
                category="electoral-politics",
            )
        # 15 rows for other category in 60-70% bucket (below 10-sample threshold)
        # total global: 5 + 15 = 20, which is >= _MIN_BUCKET_SAMPLE=10
        for i in range(15):
            _insert_market(
                conn, f"sp_{i}", f"Q_sp_{i}", "NO", 0.65,
                category="sports",
            )

        rate, count, source = get_base_rate(0.65, conn=conn, category="electoral-politics")
        # Global bucket has 20 markets total (>= 10) -> falls back to global rate
        assert source == "global_fallback"
        assert count == 20
        # 5 YES, 15 NO -> 0.25
        assert rate == pytest.approx(0.25)

    def test_category_none_unchanged(self) -> None:
        """get_base_rate(category=None) behaves identically to pre-phase behavior."""
        conn = _make_in_memory_db()
        for i in range(3):
            _insert_market(conn, f"c_{i}", f"Q_{i}", "YES", 0.65)

        rate_default, count_default, source_default = get_base_rate(0.65, conn=conn)
        rate_none, count_none, source_none = get_base_rate(0.65, conn=conn, category=None)

        assert rate_default == rate_none
        assert count_default == count_none
        assert source_default == source_none


class TestGetCategoryBaseRates:
    def test_returns_all_category(self) -> None:
        conn = _make_in_memory_db()
        _insert_market(conn, "c1", "Will Trump win the election?", "YES", 0.65)
        _insert_market(conn, "c2", "Will Biden resign?", "NO", 0.45)
        _insert_market(conn, "c3", "GDP question?", "YES", 0.55)

        rates = get_category_base_rates(conn=conn)
        assert "all" in rates
        assert rates["all"].count == 3
        assert rates["all"].yes_count == 2
        assert abs(rates["all"].yes_rate - 2 / 3) < 0.001

    def test_returns_subcategories(self) -> None:
        conn = _make_in_memory_db()
        _insert_market(conn, "c1", "Will Trump win the election?", "YES", 0.65)
        _insert_market(conn, "c2", "Will NATO strike?", "NO", 0.45)

        rates = get_category_base_rates(conn=conn)
        assert rates["elections"].count == 1
        assert rates["elections"].yes_rate == 1.0
        assert rates["conflict"].count == 1
        assert rates["conflict"].yes_rate == 0.0


# ---------------------------------------------------------------------------
# get_base_rate with category fallback
# ---------------------------------------------------------------------------

class TestGetBaseRateCategoryFallback:
    def test_bucket_with_sufficient_data_returns_bucket(self) -> None:
        conn = _make_in_memory_db()
        # Insert 12 markets in 60-70% bucket (above threshold of 10)
        for i in range(12):
            res = "YES" if i < 8 else "NO"
            _insert_market(conn, f"c{i}", f"Q{i}", res, 0.65)

        rate, count, source = get_base_rate(0.65, conn=conn)
        assert source == "bucket"
        assert count == 12
        assert abs(rate - 8 / 12) < 0.001

    def test_bucket_below_threshold_falls_back_to_subcategory(self) -> None:
        conn = _make_in_memory_db()
        # 3 markets in 60-70% bucket (below threshold)
        for i in range(3):
            _insert_market(conn, f"c{i}", f"Will Trump win election {i}?", "YES", 0.65)
        # 15 more election markets in other buckets to build subcategory data
        for i in range(15):
            _insert_market(conn, f"bg{i}", f"Will X win the election {i}?", "NO", 0.25)

        rate, count, source = get_base_rate(
            0.65, conn=conn, market_question="Will Biden win the election?"
        )
        assert source == "subcategory"
        assert count == 18  # All election markets

    def test_falls_back_to_overall_category(self) -> None:
        conn = _make_in_memory_db()
        # 5 markets in bucket (below threshold), no subcategory match
        for i in range(5):
            _insert_market(conn, f"c{i}", f"Random question {i}", "YES", 0.65)
        # 20 more markets in other buckets
        for i in range(20):
            _insert_market(conn, f"bg{i}", f"Another question {i}", "NO", 0.25)

        rate, count, source = get_base_rate(0.65, conn=conn)
        assert source == "category"
        assert count == 25  # All markets


# ---------------------------------------------------------------------------
# reconstruct_horizon_prices
# ---------------------------------------------------------------------------

class TestReconstructHorizonPrices:
    def test_reconstructs_from_snapshots(self) -> None:
        conn = _make_in_memory_db()
        # Insert a resolved market
        _insert_market(
            conn, "cond_1", "Q1", "YES", 0.65,
            end_date="2025-06-15T00:00:00",
        )
        # Insert snapshots at various days before end_date
        conn.execute(
            "INSERT INTO market_snapshots (condition_id, snapshot_date, yes_price) VALUES (?, ?, ?)",
            ("cond_1", "2025-06-14", 0.72),  # 1d before
        )
        conn.execute(
            "INSERT INTO market_snapshots (condition_id, snapshot_date, yes_price) VALUES (?, ?, ?)",
            ("cond_1", "2025-06-08", 0.61),  # 7d before
        )
        conn.commit()

        updated = reconstruct_horizon_prices(conn=conn)
        assert updated == 1

        row = conn.execute(
            "SELECT price_at_1d, price_at_7d FROM resolved_markets WHERE condition_id='cond_1'"
        ).fetchone()
        assert row[0] == pytest.approx(0.72)
        assert row[1] == pytest.approx(0.61)

    def test_no_snapshots_returns_zero(self) -> None:
        conn = _make_in_memory_db()
        _insert_market(conn, "cond_1", "Q1", "YES", 0.65)
        updated = reconstruct_horizon_prices(conn=conn)
        assert updated == 0


# ---------------------------------------------------------------------------
# TestShowCmd — CLI --category option (Task 1: 25-02)
# ---------------------------------------------------------------------------


class TestShowCmd:
    """Tests for the `show` CLI command --category option."""

    def _invoke_show(self, args: list[str], conn: sqlite3.Connection):
        """Invoke show_cmd via CliRunner with compute_base_rate_table patched to use in-memory DB."""
        runner = CliRunner()

        # We patch compute_base_rate_table and get_category_base_rates to use our in-memory conn
        import scout.base_rates as _br_mod

        original_compute = _br_mod.compute_base_rate_table
        original_cat = _br_mod.get_category_base_rates

        def _patched_compute(db_path=None, conn=None, horizon=None, category=None):
            return original_compute(conn=conn_ref, horizon=horizon, category=category)

        def _patched_cat(db_path=None, conn=None):
            return original_cat(conn=conn_ref)

        conn_ref = conn
        with (
            patch.object(_br_mod, "compute_base_rate_table", side_effect=_patched_compute),
            patch.object(_br_mod, "get_category_base_rates", side_effect=_patched_cat),
        ):
            result = runner.invoke(show_cmd, args)

        return result

    def test_show_category_filters_table(self):
        """--category filters table to only matching rows; row counts sum to 30."""
        conn = _make_in_memory_db()

        # Insert 30 markets for 'electoral-politics'
        for i in range(30):
            price = 0.55  # bucket 50-60
            resolution = "YES" if i % 2 == 0 else "NO"
            _insert_market(
                conn,
                condition_id=f"electoral_{i:03d}",
                question=f"Will candidate {i} win?",
                final_resolution=resolution,
                last_traded_price=price,
                category="electoral-politics",
            )

        # Insert 10 markets for a different category
        for i in range(10):
            _insert_market(
                conn,
                condition_id=f"other_{i:03d}",
                question=f"Other question {i}?",
                final_resolution="YES",
                last_traded_price=0.65,
                category="sports",
            )

        conn.commit()

        runner = CliRunner()
        import scout.base_rates as _br_mod

        original_compute = _br_mod.compute_base_rate_table
        original_cat = _br_mod.get_category_base_rates

        def _patched_compute(db_path=None, conn=None, horizon=None, category=None):
            return original_compute(conn=conn_ref, horizon=horizon, category=category)

        def _patched_cat(db_path=None, conn=None):
            return original_cat(conn=conn_ref)

        conn_ref = conn

        with (
            patch.object(_br_mod, "compute_base_rate_table", side_effect=_patched_compute),
            patch.object(_br_mod, "get_category_base_rates", side_effect=_patched_cat),
        ):
            result = runner.invoke(show_cmd, ["--category", "electoral-politics"])

        assert result.exit_code == 0, f"Unexpected exit code: {result.output}"
        # The category name should appear in output (in title)
        assert "electoral-politics" in result.output
        # The 30-row count should appear (as "n=30" in title)
        assert "30" in result.output

    def test_show_unknown_category_graceful(self):
        """--category with nonexistent slug exits 0 with graceful message, no crash."""
        conn = _make_in_memory_db()
        # Insert some global data so the fallback table can be displayed
        for i in range(5):
            _insert_market(
                conn,
                condition_id=f"global_{i:03d}",
                question=f"Global question {i}?",
                final_resolution="YES",
                last_traded_price=0.55,
                category="politics",
            )
        conn.commit()

        runner = CliRunner()
        import scout.base_rates as _br_mod

        original_compute = _br_mod.compute_base_rate_table
        original_cat = _br_mod.get_category_base_rates

        def _patched_compute(db_path=None, conn=None, horizon=None, category=None):
            return original_compute(conn=conn_ref, horizon=horizon, category=category)

        def _patched_cat(db_path=None, conn=None):
            return original_cat(conn=conn_ref)

        conn_ref = conn

        with (
            patch.object(_br_mod, "compute_base_rate_table", side_effect=_patched_compute),
            patch.object(_br_mod, "get_category_base_rates", side_effect=_patched_cat),
        ):
            result = runner.invoke(show_cmd, ["--category", "nonexistent-slug-xyz"])

        assert result.exit_code == 0, f"Unexpected exit: {result.output}"
        assert "No data found for category" in result.output
        # Must not be empty — shows global fallback or no-data message
        assert len(result.output.strip()) > 0

    def test_show_no_category_unchanged(self):
        """Invoking show_cmd without --category uses existing behavior (no regression)."""
        conn = _make_in_memory_db()
        for i in range(5):
            _insert_market(
                conn,
                condition_id=f"base_{i:03d}",
                question=f"Question {i}?",
                final_resolution="YES",
                last_traded_price=0.55,
                category="politics",
            )
        conn.commit()

        runner = CliRunner()
        import scout.base_rates as _br_mod

        original_compute = _br_mod.compute_base_rate_table
        original_cat = _br_mod.get_category_base_rates

        def _patched_compute(db_path=None, conn=None, horizon=None, category=None):
            return original_compute(conn=conn_ref, horizon=horizon, category=category)

        def _patched_cat(db_path=None, conn=None):
            return original_cat(conn=conn_ref)

        conn_ref = conn

        with (
            patch.object(_br_mod, "compute_base_rate_table", side_effect=_patched_compute),
            patch.object(_br_mod, "get_category_base_rates", side_effect=_patched_cat),
        ):
            result = runner.invoke(show_cmd, [])

        assert result.exit_code == 0, f"Unexpected exit: {result.output}"
        # No category filter in title — should NOT contain category-specific phrasing
        assert "No data found for category" not in result.output
        # No crash — output is non-empty
        assert len(result.output.strip()) > 0
