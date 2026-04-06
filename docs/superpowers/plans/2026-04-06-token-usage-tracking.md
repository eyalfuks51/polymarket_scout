# Token Usage Tracking Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Persist per-agent token usage to SQLite for every SCOUT run and surface it in a `TokenUsagePanel` on the dashboard.

**Architecture:** New `TokenUsageLogRow` ORM model + `log_token_usage()` helper → hooked into both v2 (`scout/pipeline.py`) and v1 (`scout/cli/daily.py`) pipelines → `GET /token-usage` FastAPI endpoint with server-side aggregation → `TokenUsagePanel` React component using Recharts stacked bar chart + agent breakdown table.

**Tech Stack:** SQLAlchemy (ORM), FastAPI + Pydantic, React + TanStack React Query, Recharts (already installed at `^3.8.1`)

---

## File Map

| Action | File | Responsibility |
|---|---|---|
| Modify | `scout/db/models.py` | Add `TokenUsageLogRow` ORM model |
| Create | `scout/db/queries.py` | `log_token_usage()` bulk-insert helper |
| Modify | `scout/pipeline.py` | Log v2 token usage after each debate |
| Modify | `scout/cli/daily.py` | Log v1 token usage after `run_analysis()` |
| Modify | `scout/api/routes.py` | Pydantic models + `GET /token-usage` endpoint |
| Modify | `dashboard/src/types/api.ts` | `TokenUsageOut` + related interfaces |
| Modify | `dashboard/src/api/client.ts` | Add `tokenUsage(days)` API call |
| Create | `dashboard/src/components/TokenUsagePanel.tsx` | Full panel component |
| Modify | `dashboard/src/App.tsx` | Mount `TokenUsagePanel` after `WhalePanel` |
| Create | `tests/test_token_usage.py` | Model, helper, and endpoint tests |

---

## Task 1: Add `TokenUsageLogRow` ORM model

**Files:**
- Modify: `scout/db/models.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_token_usage.py
"""Tests for token usage tracking: model, helper, and API endpoint."""

from __future__ import annotations

import datetime

import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session

from scout.db.models import Base, TokenUsageLogRow


@pytest.fixture()
def engine():
    eng = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(eng)
    return eng


@pytest.fixture()
def session(engine):
    with Session(engine) as sess:
        yield sess


def test_token_usage_logs_table_exists(engine):
    """token_usage_logs table must be created by Base.metadata.create_all."""
    tables = set(inspect(engine).get_table_names())
    assert "token_usage_logs" in tables


def test_token_usage_log_row_insert(session):
    """TokenUsageLogRow must insert and be retrievable."""
    now = datetime.datetime(2026, 4, 6, 12, 0, 0)
    row = TokenUsageLogRow(
        run_id="run-abc",
        pipeline="v2",
        agent="bear",
        input_tokens=4200,
        output_tokens=1800,
        markets_analyzed=5,
        logged_at=now,
    )
    session.add(row)
    session.commit()

    fetched = session.query(TokenUsageLogRow).filter_by(run_id="run-abc").all()
    assert len(fetched) == 1
    assert fetched[0].agent == "bear"
    assert fetched[0].input_tokens == 4200
    assert fetched[0].output_tokens == 1800
    assert fetched[0].markets_analyzed == 5
```

- [ ] **Step 2: Run test to verify it fails**

```bash
pytest tests/test_token_usage.py -v
```

Expected: FAIL with `ImportError: cannot import name 'TokenUsageLogRow'`

- [ ] **Step 3: Add `TokenUsageLogRow` to `scout/db/models.py`**

After the `PositionReevalRow` class (at the end of the file), add:

```python
class TokenUsageLogRow(Base):
    """Per-agent token usage log for each SCOUT pipeline run."""

    __tablename__ = "token_usage_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(String, nullable=False)
    pipeline: Mapped[str] = mapped_column(String, nullable=False)  # "v1" or "v2"
    agent: Mapped[str] = mapped_column(String, nullable=False)  # "bear", "bull", "calibrator", "tier1", "tier2"
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    markets_analyzed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    logged_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False, default=_utcnow
    )
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/test_token_usage.py -v
```

Expected: PASS (2 tests)

- [ ] **Step 5: Commit**

```bash
git add scout/db/models.py tests/test_token_usage.py
git commit -m "feat: add TokenUsageLogRow ORM model for per-agent token tracking"
```

---

## Task 2: Create `log_token_usage()` helper in `scout/db/queries.py`

**Files:**
- Create: `scout/db/queries.py`
- Modify: `tests/test_token_usage.py`

- [ ] **Step 1: Add test for the helper**

Append to `tests/test_token_usage.py`:

```python
from scout.db.queries import log_token_usage


def test_log_token_usage_inserts_one_row_per_agent(session):
    """log_token_usage must insert one TokenUsageLogRow per agent tuple."""
    log_token_usage(
        session=session,
        run_id="run-xyz",
        pipeline="v2",
        agents=[
            ("bear", 4200, 1800),
            ("bull", 4100, 1750),
            ("calibrator", 3900, 1200),
        ],
        markets_analyzed=3,
    )
    session.commit()

    rows = session.query(TokenUsageLogRow).filter_by(run_id="run-xyz").all()
    assert len(rows) == 3
    agents = {r.agent for r in rows}
    assert agents == {"bear", "bull", "calibrator"}
    for row in rows:
        assert row.pipeline == "v2"
        assert row.markets_analyzed == 3
        assert row.logged_at is not None


def test_log_token_usage_v1_tier_names(session):
    """log_token_usage works with v1 tier1/tier2 agent names."""
    log_token_usage(
        session=session,
        run_id="run-v1",
        pipeline="v1",
        agents=[
            ("tier1", 8000, 3000),
            ("tier2", 2000, 500),
        ],
        markets_analyzed=10,
    )
    session.commit()

    rows = session.query(TokenUsageLogRow).filter_by(run_id="run-v1").all()
    assert len(rows) == 2
    assert {r.agent for r in rows} == {"tier1", "tier2"}
```

- [ ] **Step 2: Run test to verify it fails**

```bash
pytest tests/test_token_usage.py::test_log_token_usage_inserts_one_row_per_agent -v
```

Expected: FAIL with `ModuleNotFoundError: No module named 'scout.db.queries'`

- [ ] **Step 3: Create `scout/db/queries.py`**

```python
"""Database query helpers for SCOUT pipeline persistence."""

from __future__ import annotations

import datetime
import uuid

from sqlalchemy.orm import Session

from scout.db.models import TokenUsageLogRow


def log_token_usage(
    session: Session,
    run_id: str,
    pipeline: str,
    agents: list[tuple[str, int, int]],
    markets_analyzed: int,
) -> None:
    """Bulk-insert one TokenUsageLogRow per agent into token_usage_logs.

    Args:
        session: SQLAlchemy session (caller must commit).
        run_id: UUID string shared across all agents in this run.
        pipeline: "v1" or "v2".
        agents: List of (agent_name, input_tokens, output_tokens) tuples.
        markets_analyzed: Number of markets processed in this run.
    """
    logged_at = datetime.datetime.utcnow()
    for agent_name, input_tokens, output_tokens in agents:
        row = TokenUsageLogRow(
            run_id=run_id,
            pipeline=pipeline,
            agent=agent_name,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            markets_analyzed=markets_analyzed,
            logged_at=logged_at,
        )
        session.add(row)
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/test_token_usage.py -v
```

Expected: PASS (4 tests)

- [ ] **Step 5: Commit**

```bash
git add scout/db/queries.py tests/test_token_usage.py
git commit -m "feat: add log_token_usage() helper in scout/db/queries.py"
```

---

## Task 3: Hook v2 token logging into `scout/pipeline.py`

**Files:**
- Modify: `scout/pipeline.py` (lines ~402–450, inside `scan_markets()` debate loop)

- [ ] **Step 1: Add the import block at the top of `scout/pipeline.py`**

After the existing imports (around line 28), add:

```python
import uuid
```

- [ ] **Step 2: Generate a `run_id` at the start of `scan_markets()`**

Find the `scan_markets` function definition. Near the top of its body (before the phase-1 loop), add:

```python
    scan_run_id = str(uuid.uuid4())
```

- [ ] **Step 3: Add token logging after each successful debate**

In the debate loop (around line 410, right after `report.total_cost_usd = debate_result.total_cost_usd`), add the DB logging block. The full updated block inside the `for report in debate_candidates:` loop should look like:

```python
        try:
            debate_result = await run_debate(
                report.market_data,
                context=report.context,
                fv_result=report.fv_result,
            )
            report.debate_result = debate_result
            report.total_cost_usd = debate_result.total_cost_usd
            logger.info(
                "scan_markets: debated %s — %s (cost=$%.4f)",
                report.market_data.condition_id,
                debate_result.recommendation,
                debate_result.total_cost_usd,
            )

            # Log token usage to DB (non-fatal)
            try:
                from scout.db.engine import get_session as _get_tu_session  # noqa: PLC0415
                from scout.db.queries import log_token_usage  # noqa: PLC0415

                tu_session = _get_tu_session()
                try:
                    log_token_usage(
                        session=tu_session,
                        run_id=scan_run_id,
                        pipeline="v2",
                        agents=[
                            ("bear", debate_result.bear_usage.input_tokens, debate_result.bear_usage.output_tokens),
                            ("bull", debate_result.bull_usage.input_tokens, debate_result.bull_usage.output_tokens),
                            ("calibrator", debate_result.calibrator_usage.input_tokens, debate_result.calibrator_usage.output_tokens),
                        ],
                        markets_analyzed=len(debate_candidates),
                    )
                    tu_session.commit()
                    logger.debug("Token usage logged for run %s", scan_run_id)
                finally:
                    tu_session.close()
            except Exception as tu_exc:  # noqa: BLE001
                logger.warning("Token usage logging failed: %s", tu_exc)
```

- [ ] **Step 4: Verify the existing pipeline tests still pass**

```bash
pytest tests/test_pipeline_v2.py tests/test_pipeline.py -v
```

Expected: all PASS (no regressions)

- [ ] **Step 5: Commit**

```bash
git add scout/pipeline.py
git commit -m "feat: log v2 per-agent token usage to DB after each debate"
```

---

## Task 4: Hook v1 token logging into `scout/cli/daily.py`

**Files:**
- Modify: `scout/cli/daily.py`

- [ ] **Step 1: Add imports to `scout/cli/daily.py`**

After the existing imports at the top, add:

```python
import uuid
```

- [ ] **Step 2: Add token logging after `run_analysis()` in `run_daily_async()`**

In `run_daily_async()`, Stage 2 block, find:

```python
            recommendations, _all_analyzed, usage_summary = await run_analysis(config=config, balance=balance)
            stats["recommendations"] = len(recommendations)
            stats["usage"] = usage_summary
```

Replace with:

```python
            daily_run_id = str(uuid.uuid4())
            recommendations, _all_analyzed, usage_summary = await run_analysis(config=config, balance=balance)
            stats["recommendations"] = len(recommendations)
            stats["usage"] = usage_summary

            # Log v1 token usage (non-fatal)
            try:
                from scout.db.queries import log_token_usage  # noqa: PLC0415

                t1 = usage_summary.get("tier1", {})
                t2 = usage_summary.get("tier2", {})
                log_token_usage(
                    session=session,
                    run_id=daily_run_id,
                    pipeline="v1",
                    agents=[
                        ("tier1", int(t1.get("input_tokens", 0)), int(t1.get("output_tokens", 0))),
                        ("tier2", int(t2.get("input_tokens", 0)), int(t2.get("output_tokens", 0))),
                    ],
                    markets_analyzed=len(_all_analyzed),
                )
                session.commit()
                logger.debug("V1 token usage logged for run %s", daily_run_id)
            except Exception as tu_exc:  # noqa: BLE001
                logger.warning("V1 token usage logging failed: %s", tu_exc)
```

- [ ] **Step 3: Verify daily pipeline tests still pass**

```bash
pytest tests/test_daily.py -v
```

Expected: all PASS

- [ ] **Step 4: Commit**

```bash
git add scout/cli/daily.py
git commit -m "feat: log v1 tier1/tier2 token usage to DB after run_analysis()"
```

---

## Task 5: Add `GET /token-usage` endpoint to `scout/api/routes.py`

**Files:**
- Modify: `scout/api/routes.py`

- [ ] **Step 1: Add Pydantic response models**

After the `WhaleTradeOut` class (around line 252), add:

```python
class AgentUsageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    agent: str
    input_tokens: int
    output_tokens: int


class RunUsageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    run_id: str
    pipeline: str
    markets_analyzed: int
    logged_at: datetime.datetime
    agents: list[AgentUsageOut]
    total_input: int
    total_output: int


class DailyTotalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    date: str
    input_tokens: int
    output_tokens: int
    runs: int


class TokenUsageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    runs: list[RunUsageOut]
    daily_totals: list[DailyTotalOut]
    agent_breakdown: list[AgentUsageOut]
```

- [ ] **Step 2: Add the import for `TokenUsageLogRow`**

Find the existing import block:

```python
from scout.db.models import (
    MarketRow,
    MarketSnapshotRow,
    PortfolioSnapshotRow,
    PositionRow,
    RecommendationRow,
    TradeRow,
    WhaleTradeRow,
)
```

Replace with:

```python
from scout.db.models import (
    MarketRow,
    MarketSnapshotRow,
    PortfolioSnapshotRow,
    PositionRow,
    RecommendationRow,
    TokenUsageLogRow,
    TradeRow,
    WhaleTradeRow,
)
```

- [ ] **Step 3: Add the `GET /token-usage` endpoint**

After the `get_whales` function at the end of `routes.py`, add:

```python
# ---------------------------------------------------------------------------
# Endpoint: GET /token-usage
# ---------------------------------------------------------------------------


@router.get("/token-usage", response_model=TokenUsageOut)
def get_token_usage(
    days: int = Query(default=7, ge=1, le=90),
    session: Session = Depends(db_session),
) -> TokenUsageOut:
    """Return per-agent token usage for the last N days, with daily totals and agent breakdown."""
    cutoff = datetime.datetime.utcnow() - datetime.timedelta(days=days)

    rows = (
        session.query(TokenUsageLogRow)
        .filter(TokenUsageLogRow.logged_at >= cutoff)
        .order_by(TokenUsageLogRow.logged_at.desc())
        .all()
    )

    # Group rows by run_id
    runs_map: dict[str, list[TokenUsageLogRow]] = {}
    for row in rows:
        runs_map.setdefault(row.run_id, []).append(row)

    run_list: list[RunUsageOut] = []
    for run_id, run_rows in runs_map.items():
        agents_out = [
            AgentUsageOut(
                agent=r.agent,
                input_tokens=r.input_tokens,
                output_tokens=r.output_tokens,
            )
            for r in run_rows
        ]
        run_list.append(
            RunUsageOut(
                run_id=run_id,
                pipeline=run_rows[0].pipeline,
                markets_analyzed=run_rows[0].markets_analyzed,
                logged_at=run_rows[0].logged_at,
                agents=agents_out,
                total_input=sum(r.input_tokens for r in run_rows),
                total_output=sum(r.output_tokens for r in run_rows),
            )
        )
    # Sort runs by logged_at desc
    run_list.sort(key=lambda r: r.logged_at, reverse=True)

    # Daily totals: group by date string
    daily_map: dict[str, dict] = {}
    for row in rows:
        date_key = row.logged_at.strftime("%Y-%m-%d")
        if date_key not in daily_map:
            daily_map[date_key] = {"input_tokens": 0, "output_tokens": 0, "run_ids": set()}
        daily_map[date_key]["input_tokens"] += row.input_tokens
        daily_map[date_key]["output_tokens"] += row.output_tokens
        daily_map[date_key]["run_ids"].add(row.run_id)

    daily_totals = [
        DailyTotalOut(
            date=date_key,
            input_tokens=v["input_tokens"],
            output_tokens=v["output_tokens"],
            runs=len(v["run_ids"]),
        )
        for date_key, v in sorted(daily_map.items())
    ]

    # Agent breakdown: group by agent name across all rows
    agent_map: dict[str, dict] = {}
    for row in rows:
        if row.agent not in agent_map:
            agent_map[row.agent] = {"input_tokens": 0, "output_tokens": 0}
        agent_map[row.agent]["input_tokens"] += row.input_tokens
        agent_map[row.agent]["output_tokens"] += row.output_tokens

    agent_breakdown = sorted(
        [
            AgentUsageOut(
                agent=agent,
                input_tokens=v["input_tokens"],
                output_tokens=v["output_tokens"],
            )
            for agent, v in agent_map.items()
        ],
        key=lambda a: a.input_tokens + a.output_tokens,
        reverse=True,
    )

    return TokenUsageOut(
        runs=run_list,
        daily_totals=daily_totals,
        agent_breakdown=agent_breakdown,
    )
```

- [ ] **Step 4: Commit**

```bash
git add scout/api/routes.py
git commit -m "feat: add GET /token-usage endpoint with runs, daily totals, agent breakdown"
```

---

## Task 6: Write API endpoint tests

**Files:**
- Modify: `tests/test_token_usage.py`

- [ ] **Step 1: Add endpoint tests**

Append to `tests/test_token_usage.py`:

```python
import datetime
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from scout.api.routes import router, db_session
from fastapi import FastAPI


def _make_api_client_with_data():
    """Create a TestClient with in-memory DB seeded with token usage rows."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)

    # Seed token usage rows
    now = datetime.datetime.utcnow()
    with SessionLocal() as sess:
        sess.add(TokenUsageLogRow(
            run_id="run-1",
            pipeline="v2",
            agent="bear",
            input_tokens=4200,
            output_tokens=1800,
            markets_analyzed=5,
            logged_at=now,
        ))
        sess.add(TokenUsageLogRow(
            run_id="run-1",
            pipeline="v2",
            agent="bull",
            input_tokens=4100,
            output_tokens=1750,
            markets_analyzed=5,
            logged_at=now,
        ))
        sess.add(TokenUsageLogRow(
            run_id="run-1",
            pipeline="v2",
            agent="calibrator",
            input_tokens=3900,
            output_tokens=1200,
            markets_analyzed=5,
            logged_at=now,
        ))
        sess.commit()

    app = FastAPI()
    app.include_router(router, prefix="/api")

    def override_db():
        with SessionLocal() as s:
            yield s

    app.dependency_overrides[db_session] = override_db
    return TestClient(app)


def test_token_usage_endpoint_returns_200():
    client = _make_api_client_with_data()
    response = client.get("/api/token-usage")
    assert response.status_code == 200


def test_token_usage_endpoint_runs_grouped_by_run_id():
    client = _make_api_client_with_data()
    data = client.get("/api/token-usage").json()
    assert len(data["runs"]) == 1
    run = data["runs"][0]
    assert run["run_id"] == "run-1"
    assert run["pipeline"] == "v2"
    assert run["markets_analyzed"] == 5
    assert len(run["agents"]) == 3
    assert run["total_input"] == 4200 + 4100 + 3900
    assert run["total_output"] == 1800 + 1750 + 1200


def test_token_usage_endpoint_agent_breakdown():
    client = _make_api_client_with_data()
    data = client.get("/api/token-usage").json()
    agents = {a["agent"] for a in data["agent_breakdown"]}
    assert agents == {"bear", "bull", "calibrator"}


def test_token_usage_endpoint_daily_totals():
    client = _make_api_client_with_data()
    data = client.get("/api/token-usage").json()
    assert len(data["daily_totals"]) == 1
    day = data["daily_totals"][0]
    assert day["runs"] == 1
    assert day["input_tokens"] == 4200 + 4100 + 3900


def test_token_usage_endpoint_empty_when_no_data():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)

    app = FastAPI()
    app.include_router(router, prefix="/api")

    def override_db():
        with SessionLocal() as s:
            yield s

    app.dependency_overrides[db_session] = override_db
    client = TestClient(app)

    data = client.get("/api/token-usage").json()
    assert data["runs"] == []
    assert data["daily_totals"] == []
    assert data["agent_breakdown"] == []
```

- [ ] **Step 2: Run all token usage tests**

```bash
pytest tests/test_token_usage.py -v
```

Expected: all PASS

- [ ] **Step 3: Run full test suite to check regressions**

```bash
pytest --tb=short -q
```

Expected: all pass (or same failures as before this feature)

- [ ] **Step 4: Commit**

```bash
git add tests/test_token_usage.py
git commit -m "test: add full test coverage for token usage model, helper, and endpoint"
```

---

## Task 7: Add TypeScript types for the new endpoint

**Files:**
- Modify: `dashboard/src/types/api.ts`

- [ ] **Step 1: Append new interfaces to `dashboard/src/types/api.ts`**

At the end of the file, add:

```typescript
export interface AgentUsageOut {
  agent: string
  input_tokens: number
  output_tokens: number
}

export interface RunUsageOut {
  run_id: string
  pipeline: string
  markets_analyzed: number
  logged_at: string
  agents: AgentUsageOut[]
  total_input: number
  total_output: number
}

export interface DailyTotalOut {
  date: string
  input_tokens: number
  output_tokens: number
  runs: number
}

export interface TokenUsageOut {
  runs: RunUsageOut[]
  daily_totals: DailyTotalOut[]
  agent_breakdown: AgentUsageOut[]
}
```

- [ ] **Step 2: Commit**

```bash
git add dashboard/src/types/api.ts
git commit -m "feat: add TokenUsageOut TypeScript interfaces"
```

---

## Task 8: Add `tokenUsage()` to the API client

**Files:**
- Modify: `dashboard/src/api/client.ts`

- [ ] **Step 1: Add import of `TokenUsageOut`**

Find the existing import at the top:

```typescript
import type {
  MarketOut,
  RecommendationOut,
  PortfolioOut,
  SnapshotOut,
  PerformanceOut,
  CalibrationOut,
  WhaleTradeOut,
} from '../types/api'
```

Replace with:

```typescript
import type {
  MarketOut,
  RecommendationOut,
  PortfolioOut,
  SnapshotOut,
  PerformanceOut,
  CalibrationOut,
  WhaleTradeOut,
  TokenUsageOut,
} from '../types/api'
```

- [ ] **Step 2: Add `tokenUsage` to the `api` object**

After `scanStatus`, add:

```typescript
  tokenUsage: (days: number = 7): Promise<TokenUsageOut> =>
    fetch(`${BASE}/token-usage?days=${days}`).then(checkOk).then((r) => r.json()),
```

- [ ] **Step 3: Commit**

```bash
git add dashboard/src/api/client.ts
git commit -m "feat: add tokenUsage() API client call"
```

---

## Task 9: Build `TokenUsagePanel` component

**Files:**
- Create: `dashboard/src/components/TokenUsagePanel.tsx`

- [ ] **Step 1: Create the component**

```tsx
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from 'recharts'
import { api } from '../api/client'

function fmtTokens(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K`
  return String(n)
}

const PERIOD_OPTIONS = [
  { label: '7d', days: 7 },
  { label: '14d', days: 14 },
  { label: '30d', days: 30 },
]

export function TokenUsagePanel() {
  const [days, setDays] = useState(7)

  const { data, isLoading } = useQuery({
    queryKey: ['token-usage', days],
    queryFn: () => api.tokenUsage(days),
    refetchInterval: 60_000,
    staleTime: 60_000,
  })

  const totalTokens =
    (data?.agent_breakdown ?? []).reduce(
      (sum, a) => sum + a.input_tokens + a.output_tokens,
      0,
    )
  const totalRuns = (data?.daily_totals ?? []).reduce((sum, d) => sum + d.runs, 0)
  const avgPerRun = totalRuns > 0 ? Math.round(totalTokens / totalRuns) : 0

  const chartData = (data?.daily_totals ?? []).map((d) => ({
    date: d.date.slice(5), // "04-06" from "2026-04-06"
    Input: d.input_tokens,
    Output: d.output_tokens,
  }))

  const agentTotal = (data?.agent_breakdown ?? []).reduce(
    (sum, a) => sum + a.input_tokens + a.output_tokens,
    0,
  )

  return (
    <div className="bg-slate-800 border border-slate-700 rounded p-3">
      {/* Header row */}
      <div className="flex items-center justify-between mb-3">
        <div className="text-xs text-slate-400 uppercase tracking-wide">
          Token Usage
        </div>
        <div className="flex gap-1">
          {PERIOD_OPTIONS.map((opt) => (
            <button
              key={opt.days}
              onClick={() => setDays(opt.days)}
              className={`px-2 py-0.5 text-xs rounded ${
                days === opt.days
                  ? 'bg-blue-600 text-white'
                  : 'bg-slate-700 text-slate-400 hover:bg-slate-600'
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>
      </div>

      {isLoading && (
        <div className="text-slate-500 text-xs py-8 text-center">
          Loading token usage...
        </div>
      )}

      {!isLoading && totalRuns === 0 && (
        <div className="text-slate-500 text-xs py-8 text-center">
          No usage data yet — run a scan to start tracking
        </div>
      )}

      {!isLoading && totalRuns > 0 && (
        <>
          {/* Summary stat cards */}
          <div className="grid grid-cols-3 gap-2 mb-4">
            <div className="bg-slate-700/50 rounded p-2">
              <div className="text-xs text-slate-400">Total Tokens</div>
              <div className="text-sm font-mono text-slate-100 mt-0.5">
                {fmtTokens(totalTokens)}
              </div>
            </div>
            <div className="bg-slate-700/50 rounded p-2">
              <div className="text-xs text-slate-400">Runs</div>
              <div className="text-sm font-mono text-slate-100 mt-0.5">
                {totalRuns}
              </div>
            </div>
            <div className="bg-slate-700/50 rounded p-2">
              <div className="text-xs text-slate-400">Avg / Run</div>
              <div className="text-sm font-mono text-slate-100 mt-0.5">
                {fmtTokens(avgPerRun)}
              </div>
            </div>
          </div>

          {/* Daily bar chart */}
          <div className="mb-4">
            <ResponsiveContainer width="100%" height={140}>
              <BarChart data={chartData} margin={{ top: 0, right: 0, bottom: 0, left: 0 }}>
                <XAxis
                  dataKey="date"
                  tick={{ fontSize: 10, fill: '#94a3b8' }}
                  axisLine={false}
                  tickLine={false}
                />
                <YAxis
                  tickFormatter={fmtTokens}
                  tick={{ fontSize: 10, fill: '#94a3b8' }}
                  axisLine={false}
                  tickLine={false}
                  width={40}
                />
                <Tooltip
                  formatter={(value: number) => fmtTokens(value)}
                  contentStyle={{
                    backgroundColor: '#1e293b',
                    border: '1px solid #334155',
                    borderRadius: '4px',
                    fontSize: '11px',
                  }}
                />
                <Legend
                  wrapperStyle={{ fontSize: '10px', color: '#94a3b8' }}
                />
                <Bar dataKey="Input" stackId="a" fill="#60a5fa" radius={[0, 0, 0, 0]} />
                <Bar dataKey="Output" stackId="a" fill="#34d399" radius={[2, 2, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>

          {/* Agent breakdown table */}
          <div className="space-y-1">
            {(data?.agent_breakdown ?? []).map((a) => {
              const total = a.input_tokens + a.output_tokens
              const pct = agentTotal > 0 ? (total / agentTotal) * 100 : 0
              return (
                <div key={a.agent} className="flex items-center gap-2 text-xs">
                  <span className="w-20 text-slate-400 font-mono capitalize">
                    {a.agent}
                  </span>
                  <div className="flex-1 bg-slate-700 rounded-full h-1.5">
                    <div
                      className="bg-blue-500 h-1.5 rounded-full"
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                  <span className="w-12 text-right font-mono text-slate-300">
                    {fmtTokens(total)}
                  </span>
                  <span className="w-8 text-right font-mono text-slate-500">
                    {pct.toFixed(0)}%
                  </span>
                </div>
              )
            })}
          </div>
        </>
      )}
    </div>
  )
}
```

- [ ] **Step 2: Commit**

```bash
git add dashboard/src/components/TokenUsagePanel.tsx
git commit -m "feat: add TokenUsagePanel component with bar chart and agent breakdown"
```

---

## Task 10: Mount `TokenUsagePanel` in `App.tsx`

**Files:**
- Modify: `dashboard/src/App.tsx`

- [ ] **Step 1: Add import**

After `import { PortfolioPanel } from './components/PortfolioPanel'`, add:

```typescript
import { TokenUsagePanel } from './components/TokenUsagePanel'
```

- [ ] **Step 2: Add panel to the layout**

Find the "Row 6" comment block:

```tsx
        {/* Row 6: Whale Activity + Open Positions */}
        <div className="grid grid-cols-2 gap-3">
          <WhalePanel />
          <PortfolioPanel positions={portfolio?.open_positions ?? []} />
        </div>
```

Replace with:

```tsx
        {/* Row 6: Whale Activity + Open Positions */}
        <div className="grid grid-cols-2 gap-3">
          <WhalePanel />
          <PortfolioPanel positions={portfolio?.open_positions ?? []} />
        </div>

        {/* Row 7: Token Usage */}
        <TokenUsagePanel />
```

- [ ] **Step 3: Verify the dashboard builds without TypeScript errors**

```bash
cd dashboard && npm run build
```

Expected: build succeeds with no errors

- [ ] **Step 4: Commit**

```bash
git add dashboard/src/App.tsx
git commit -m "feat: mount TokenUsagePanel in dashboard below Whale/Portfolio row"
```

---

## Task 11: End-to-end smoke test

- [ ] **Step 1: Start the API server**

```bash
cd /c/dev/github/personal/polymarket_scout
uvicorn scout.api.main:app --reload --port 8000
```

- [ ] **Step 2: Hit the token-usage endpoint directly**

```bash
curl http://localhost:8000/api/token-usage
```

Expected: JSON with `{"runs": [], "daily_totals": [], "agent_breakdown": []}` (empty — no runs yet, correct)

- [ ] **Step 3: Start the dashboard dev server**

```bash
cd dashboard && npm run dev
```

- [ ] **Step 4: Open the dashboard**

Navigate to `http://localhost:5173` — scroll to the bottom. You should see:

- "TOKEN USAGE" panel header with 7d / 14d / 30d pills
- "No usage data yet — run a scan to start tracking" empty state

- [ ] **Step 5: Trigger a scan from the UI and verify data appears**

Click "Scan" button. After the scan completes, the panel should refresh (within 60s) and show:

- 3 summary mini-cards (Total Tokens, Runs, Avg / Run)
- Stacked bar chart with at least one bar
- Agent breakdown table (bear, bull, calibrator rows)

- [ ] **Step 6: Final commit**

```bash
git add -A
git commit -m "feat: token usage tracking — DB, API, and dashboard panel complete"
```
