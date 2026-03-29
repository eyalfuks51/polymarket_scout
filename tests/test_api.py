"""Tests for FastAPI endpoint handlers in scout/api/routes.py."""

from __future__ import annotations

import datetime
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from scout.db.models import (
    Base,
    MarketRow,
    MarketSnapshotRow,
    PortfolioSnapshotRow,
    PositionRow,
    RecommendationRow,
    TradeRow,
    WhaleTradeRow,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

_NOW = datetime.datetime(2025, 6, 1, 12, 0, 0, tzinfo=datetime.timezone.utc)
_FUTURE = _NOW + datetime.timedelta(days=30)


def _make_engine():
    # StaticPool ensures all threads share the same in-memory connection,
    # so tables created on one thread are visible from request handler threads.
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return engine


def _seed_data(session) -> None:
    """Seed minimal test data for all endpoints."""
    market = MarketRow(
        condition_id="market-001",
        question="Will X happen?",
        description="A test market",
        category="politics",
        slug="will-x-happen",
        volume_24h=1000.0,
        liquidity=5000.0,
        end_date=_FUTURE,
        active=True,
        last_scanned_at=_NOW,
        created_at=_NOW,
        updated_at=_NOW,
    )
    snapshot = MarketSnapshotRow(
        condition_id="market-001",
        yes_price=0.55,
        no_price=0.45,
        volume_24h=1000.0,
        liquidity=5000.0,
        scanned_at=_NOW,
    )
    rec = RecommendationRow(
        condition_id="market-001",
        side="YES",
        ai_probability=0.70,
        market_price=0.55,
        edge=0.15,
        confidence="HIGH",
        reasoning="Strong signal",
        composite_score=0.80,
        status="active",
        created_at=_NOW,
    )
    trade = TradeRow(
        condition_id="market-001",
        recommendation_id=1,
        side="YES",
        entry_price=0.55,
        size_usd=10.0,
        shares=18.18,
        slippage=0.01,
        created_at=_NOW,
    )
    position = PositionRow(
        condition_id="market-001",
        trade_id=1,
        side="YES",
        entry_price=0.55,
        current_price=0.60,
        shares=18.18,
        size_usd=10.0,
        unrealized_pnl=0.91,
        status="open",
        opened_at=_NOW,
    )
    snapshot_row = PortfolioSnapshotRow(
        balance=195.0,
        unrealized_pnl=0.91,
        realized_pnl=0.0,
        roi=-0.025,
        win_rate=0.5,
        open_positions=1,
        snapshot_at=_NOW,
    )
    whale = WhaleTradeRow(
        condition_id="market-001",
        token_id="token-abc",
        side="BUY",
        size_usd=5000.0,
        price=0.55,
        detected_at=_NOW,
    )
    session.add_all([market, snapshot, rec, trade, position, snapshot_row, whale])
    session.commit()


@pytest.fixture
def client_with_data():
    """Test client with seeded database."""
    from scout.api import create_app
    from scout.api.routes import db_session

    engine = _make_engine()
    Session = sessionmaker(bind=engine)

    def override_session():
        session = Session()
        try:
            yield session
        finally:
            session.close()

    app = create_app()
    app.dependency_overrides[db_session] = override_session

    # Seed data
    session = Session()
    _seed_data(session)
    session.close()

    with TestClient(app) as c:
        yield c


@pytest.fixture
def client_empty():
    """Test client with empty database."""
    from scout.api import create_app
    from scout.api.routes import db_session

    engine = _make_engine()
    Session = sessionmaker(bind=engine)

    def override_session():
        session = Session()
        try:
            yield session
        finally:
            session.close()

    app = create_app()
    app.dependency_overrides[db_session] = override_session

    with TestClient(app) as c:
        yield c


# ---------------------------------------------------------------------------
# Tests: GET /api/markets
# ---------------------------------------------------------------------------


class TestGetMarkets:
    def test_returns_200_with_list(self, client_with_data):
        resp = client_with_data.get("/api/markets")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        assert len(data) == 1

    def test_market_has_required_fields(self, client_with_data):
        data = client_with_data.get("/api/markets").json()
        m = data[0]
        assert m["condition_id"] == "market-001"
        assert m["question"] == "Will X happen?"
        assert m["yes_price"] == pytest.approx(0.55)
        assert m["no_price"] == pytest.approx(0.45)
        assert m["edge"] == pytest.approx(0.15)

    def test_empty_db_returns_empty_list(self, client_empty):
        data = client_empty.get("/api/markets").json()
        assert data == []


# ---------------------------------------------------------------------------
# Tests: GET /api/recommendations
# ---------------------------------------------------------------------------


class TestGetRecommendations:
    def test_returns_200_with_list(self, client_with_data):
        resp = client_with_data.get("/api/recommendations")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        assert len(data) == 1

    def test_recommendation_has_question_field(self, client_with_data):
        data = client_with_data.get("/api/recommendations").json()
        rec = data[0]
        assert rec["question"] == "Will X happen?"
        assert rec["side"] == "YES"
        assert rec["edge"] == pytest.approx(0.15)
        assert rec["status"] == "active"

    def test_status_active_filter(self, client_with_data):
        data = client_with_data.get("/api/recommendations?status=active").json()
        assert len(data) == 1

    def test_status_filter_no_match(self, client_with_data):
        data = client_with_data.get("/api/recommendations?status=closed").json()
        assert data == []

    def test_empty_db_returns_empty_list(self, client_empty):
        data = client_empty.get("/api/recommendations").json()
        assert data == []


# ---------------------------------------------------------------------------
# Tests: GET /api/portfolio
# ---------------------------------------------------------------------------


class TestGetPortfolio:
    def test_returns_200(self, client_with_data):
        resp = client_with_data.get("/api/portfolio")
        assert resp.status_code == 200

    def test_portfolio_has_required_fields(self, client_with_data):
        data = client_with_data.get("/api/portfolio").json()
        assert data["balance"] == pytest.approx(195.0)
        assert data["unrealized_pnl"] == pytest.approx(0.91)
        assert data["realized_pnl"] == pytest.approx(0.0)
        assert data["roi"] == pytest.approx(-0.025)
        assert data["win_rate"] == pytest.approx(0.5)
        assert isinstance(data["open_positions"], list)

    def test_open_positions_have_question(self, client_with_data):
        data = client_with_data.get("/api/portfolio").json()
        positions = data["open_positions"]
        assert len(positions) == 1
        assert positions[0]["question"] == "Will X happen?"
        assert positions[0]["side"] == "YES"

    def test_empty_db_returns_defaults(self, client_empty):
        data = client_empty.get("/api/portfolio").json()
        assert data["balance"] == pytest.approx(200.0)
        assert data["unrealized_pnl"] == pytest.approx(0.0)
        assert data["realized_pnl"] == pytest.approx(0.0)
        assert data["roi"] == pytest.approx(0.0)
        assert data["win_rate"] == pytest.approx(0.0)
        assert data["open_positions"] == []


# ---------------------------------------------------------------------------
# Tests: GET /api/portfolio/history
# ---------------------------------------------------------------------------


class TestGetPortfolioHistory:
    def test_returns_200_with_list(self, client_with_data):
        resp = client_with_data.get("/api/portfolio/history")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        assert len(data) == 1

    def test_snapshot_has_required_fields(self, client_with_data):
        data = client_with_data.get("/api/portfolio/history").json()
        snap = data[0]
        assert snap["balance"] == pytest.approx(195.0)
        assert snap["roi"] == pytest.approx(-0.025)
        assert "snapshot_at" in snap

    def test_empty_db_returns_empty_list(self, client_empty):
        data = client_empty.get("/api/portfolio/history").json()
        assert data == []


# ---------------------------------------------------------------------------
# Tests: GET /api/performance
# ---------------------------------------------------------------------------


class TestGetPerformance:
    def test_returns_200(self, client_with_data):
        resp = client_with_data.get("/api/performance")
        assert resp.status_code == 200

    def test_performance_has_required_fields(self, client_with_data):
        data = client_with_data.get("/api/performance").json()
        assert "win_rate" in data
        assert "avg_edge" in data
        assert "roi" in data
        assert "total_trades" in data
        assert isinstance(data["calibration_buckets"], list)
        assert data["total_trades"] == 1
        assert data["avg_edge"] == pytest.approx(0.15)

    def test_empty_db_returns_defaults(self, client_empty):
        data = client_empty.get("/api/performance").json()
        assert data["win_rate"] == pytest.approx(0.0)
        assert data["avg_edge"] == pytest.approx(0.0)
        assert data["roi"] == pytest.approx(0.0)
        assert data["total_trades"] == 0
        assert data["calibration_buckets"] == []


# ---------------------------------------------------------------------------
# Tests: GET /api/whales
# ---------------------------------------------------------------------------


class TestGetWhales:
    def test_returns_200_with_list(self, client_with_data):
        resp = client_with_data.get("/api/whales")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        assert len(data) == 1

    def test_whale_has_question_field(self, client_with_data):
        data = client_with_data.get("/api/whales").json()
        whale = data[0]
        assert whale["question"] == "Will X happen?"
        assert whale["side"] == "BUY"
        assert whale["size_usd"] == pytest.approx(5000.0)
        assert whale["token_id"] == "token-abc"

    def test_empty_db_returns_empty_list(self, client_empty):
        data = client_empty.get("/api/whales").json()
        assert data == []


# ---------------------------------------------------------------------------
# Tests: CORS headers
# ---------------------------------------------------------------------------


class TestCORS:
    def test_cors_headers_for_localhost_5173(self, client_with_data):
        resp = client_with_data.get(
            "/api/markets", headers={"Origin": "http://localhost:5173"}
        )
        assert resp.status_code == 200
        assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"

    def test_cors_preflight_options(self, client_with_data):
        resp = client_with_data.options(
            "/api/markets",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert resp.status_code == 200
        assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"


# ---------------------------------------------------------------------------
# Fixtures: scan endpoint test client
# ---------------------------------------------------------------------------


@pytest.fixture
def scan_client():
    """Test client for scan endpoints with isolated _scan_state reset."""
    from scout.api import create_app
    from scout.api.routes import db_session, _scan_state

    engine = _make_engine()
    Session = sessionmaker(bind=engine)

    def override_session():
        session = Session()
        try:
            yield session
        finally:
            session.close()

    app = create_app()
    app.dependency_overrides[db_session] = override_session

    # Reset scan state before each test
    _scan_state["running"] = False
    _scan_state["run_id"] = None
    _scan_state["last_run"] = None

    with TestClient(app) as c:
        yield c

    # Reset scan state after each test (teardown)
    _scan_state["running"] = False
    _scan_state["run_id"] = None
    _scan_state["last_run"] = None


# ---------------------------------------------------------------------------
# Tests: POST /api/scan
# ---------------------------------------------------------------------------


class TestPostScan:
    def test_returns_202_with_run_id_when_idle(self, scan_client):
        """POST /scan returns 202 with run_id and status=accepted when no scan running."""
        with patch("scout.api.routes._run_scan_pipeline", new_callable=AsyncMock):
            resp = scan_client.post("/api/scan")
        assert resp.status_code == 202
        data = resp.json()
        assert "run_id" in data
        assert data["status"] == "accepted"
        assert isinstance(data["run_id"], str)
        assert len(data["run_id"]) > 0

    def test_returns_409_when_scan_already_running(self, scan_client):
        """POST /scan returns 409 when a scan is already in progress."""
        from scout.api.routes import _scan_state

        _scan_state["running"] = True
        _scan_state["run_id"] = "existing-run-id"

        resp = scan_client.post("/api/scan")
        assert resp.status_code == 409
        data = resp.json()
        assert "detail" in data


# ---------------------------------------------------------------------------
# Tests: GET /api/scan/{run_id}/status
# ---------------------------------------------------------------------------


class TestGetScanStatus:
    def test_returns_running_while_scan_in_progress(self, scan_client):
        """GET /scan/{run_id}/status returns running while scan in progress."""
        from scout.api.routes import _scan_state

        run_id = "test-run-123"
        _scan_state["running"] = True
        _scan_state["run_id"] = run_id

        resp = scan_client.get(f"/api/scan/{run_id}/status")
        assert resp.status_code == 200
        data = resp.json()
        assert data["run_id"] == run_id
        assert data["status"] == "running"

    def test_returns_404_for_unknown_run_id(self, scan_client):
        """GET /scan/{run_id}/status returns 404 for unknown run_id."""
        resp = scan_client.get("/api/scan/unknown-run-id/status")
        assert resp.status_code == 404

    def test_returns_complete_after_scan_finishes(self, scan_client):
        """GET /scan/{run_id}/status returns complete after scan finishes."""
        from scout.api.routes import _scan_state

        run_id = "completed-run-456"
        _scan_state["running"] = False
        _scan_state["run_id"] = None
        _scan_state["last_run"] = {"run_id": run_id, "status": "complete", "stats": {}}

        resp = scan_client.get(f"/api/scan/{run_id}/status")
        assert resp.status_code == 200
        data = resp.json()
        assert data["run_id"] == run_id
        assert data["status"] == "complete"

    def test_returns_error_when_scan_failed(self, scan_client):
        """GET /scan/{run_id}/status returns error when scan encountered exception."""
        from scout.api.routes import _scan_state

        run_id = "failed-run-789"
        _scan_state["running"] = False
        _scan_state["run_id"] = None
        _scan_state["last_run"] = {
            "run_id": run_id,
            "status": "error",
            "error": "Something went wrong",
        }

        resp = scan_client.get(f"/api/scan/{run_id}/status")
        assert resp.status_code == 200
        data = resp.json()
        assert data["run_id"] == run_id
        assert data["status"] == "error"


# ---------------------------------------------------------------------------
# Tests: scout serve CLI command
# ---------------------------------------------------------------------------


class TestServeCommand:
    def test_serve_command_registered(self):
        """scout CLI has 'serve' command registered."""
        from scout.cli.bridge import cli

        command_names = [c for c in cli.commands]
        assert "serve" in command_names
