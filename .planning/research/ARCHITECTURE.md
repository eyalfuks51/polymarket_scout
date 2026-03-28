# Architecture Research

**Domain:** Prediction market analysis and paper trading system
**Researched:** 2026-03-28
**Confidence:** HIGH

## Standard Architecture

### System Overview

```
┌─────────────────────────────────────────────────────────────────────┐
│                         External Inputs                              │
│  ┌──────────────────┐  ┌──────────────────┐  ┌──────────────────┐  │
│  │  Gamma API       │  │  CLOB API        │  │  Claude AI API   │  │
│  │  (market meta)   │  │  (prices/trades) │  │  (probability    │
│  │  gamma-api.      │  │  clob.polymarket │  │   estimation)    │
│  │  polymarket.com  │  │  .com            │  │                  │
│  └────────┬─────────┘  └────────┬─────────┘  └────────┬─────────┘  │
└───────────┼─────────────────────┼────────────────────┼─────────────┘
            │                     │                     │
┌───────────▼─────────────────────▼─────────────────────▼─────────────┐
│                        Ingestion Layer                                │
│  ┌──────────────────────┐  ┌──────────────────────────────────────┐  │
│  │  Gamma API Client    │  │  CLOB API Client                     │  │
│  │  - fetch_markets()   │  │  - get_prices()                      │  │
│  │  - filter criteria   │  │  - get_order_book()                  │  │
│  │  - parse events      │  │  - get_trades() (whale tracker)      │  │
│  └──────────┬───────────┘  └──────────────────┬───────────────────┘  │
└─────────────┼────────────────────────────────┼─────────────────────┘
              │                                │
┌─────────────▼────────────────────────────────▼─────────────────────┐
│                        Analysis Pipeline                             │
│  ┌──────────────────┐  ┌──────────────────┐  ┌──────────────────┐  │
│  │  Market Filter   │  │  Claude Analyzer │  │  Whale Tracker   │  │
│  │  - volume check  │  │  - probability   │  │  - large trades  │  │
│  │  - liquidity     │  │    estimation    │  │  - wallet size   │  │
│  │  - time to expiry│  │  - edge calc     │  │  - signal weight │  │
│  └────────┬─────────┘  └────────┬─────────┘  └────────┬─────────┘  │
│           └────────────────────┬┘────────────────────┘              │
│                                ▼                                     │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │                    Signal Composer                            │   │
│  │  composite_score = f(edge, confidence, whale_signal, volume) │   │
│  └──────────────────────────────┬───────────────────────────────┘   │
└──────────────────────────────────┼──────────────────────────────────┘
                                   │
┌──────────────────────────────────▼──────────────────────────────────┐
│                         Rules Engine                                 │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │  RulesConfig (dataclass)                                      │   │
│  │  - min_edge_threshold    - max_positions                      │   │
│  │  - min_liquidity         - min_confidence                     │   │
│  │  - max_kelly_fraction    - min_volume_24h                     │   │
│  └──────────────────────────────┬───────────────────────────────┘   │
│             PASS                 │               FAIL                │
│              ▼                   │                 ▼                 │
│  [Recommendation]         [Rejected]        [Logged + Skipped]      │
└──────────────────────────────────┼──────────────────────────────────┘
                                   │
┌──────────────────────────────────▼──────────────────────────────────┐
│                       Paper Trading Engine                           │
│  ┌──────────────────┐  ┌──────────────────┐  ┌──────────────────┐  │
│  │  Position Sizer  │  │  Portfolio Mgr   │  │  P&L Calculator  │  │
│  │  - Kelly formula │  │  - open/close    │  │  - mark-to-mkt   │  │
│  │  - balance check │  │  - balance track │  │  - ROI / win rate│  │
│  └────────┬─────────┘  └────────┬─────────┘  └────────┬─────────┘  │
└───────────┼─────────────────────┼────────────────────┼─────────────┘
            │                     │                     │
┌───────────▼─────────────────────▼─────────────────────▼─────────────┐
│                          SQLite Database                              │
│  ┌────────────┐  ┌────────────┐  ┌────────────┐  ┌────────────┐    │
│  │  markets   │  │  recs      │  │  positions │  │  perf_log  │    │
│  │  (scanned) │  │  (scored)  │  │  (trades)  │  │  (history) │    │
│  └────────────┘  └────────────┘  └────────────┘  └────────────┘    │
└─────────────────────────┬───────────────────────────────────────────┘
                          │
         ┌────────────────┴────────────────┐
         │                                 │
┌────────▼──────────┐             ┌────────▼──────────┐
│  Notification     │             │  FastAPI Backend  │
│  Service          │             │  (Dashboard API)  │
│  - new recs alert │             │  - /markets       │
│  - daily digest   │             │  - /recs          │
│  - Telegram push  │             │  - /portfolio     │
└───────────────────┘             │  - /performance   │
                                  └────────┬──────────┘
                                           │
                                  ┌────────▼──────────┐
                                  │  React Frontend   │
                                  │  - market scanner │
                                  │  - rec history    │
                                  │  - portfolio view │
                                  │  - perf chart     │
                                  └───────────────────┘
```

### Component Responsibilities

| Component | Responsibility | Typical Implementation |
|-----------|----------------|------------------------|
| Gamma API Client | Fetch active markets, filter by criteria (volume, liquidity, expiry), parse event/market/token hierarchy | `httpx` or `requests` with retry logic; returns `Market` Pydantic models |
| CLOB API Client | Fetch current prices (best bid/ask), order book depth, recent large trades for whale detection | `httpx`; maps CLOB token IDs from Gamma market data |
| Market Filter | Pre-screen markets before expensive Claude API calls; removes illiquid/near-expiry markets | Pure function, configurable thresholds via dataclass |
| Claude Analyzer | Estimate true probability via LLM, return structured JSON (probability, confidence, reasoning) | `anthropic` SDK; structured output with tool_use or JSON mode |
| Whale Tracker | Detect large trades from CLOB trade history, infer directional signal, weight by size | Threshold-based classification, stores wallet trade patterns |
| Signal Composer | Combine AI edge + confidence + whale signal into single composite score | Weighted formula, normalized 0–100 |
| Rules Engine | Apply business rules to composite scores to decide if recommendation is generated | Dataclass config, pure filter functions, logs rejections |
| Position Sizer | Calculate stake using fractional Kelly Criterion given edge and virtual balance | Kelly formula: `f = (p*b - q) / b` with fraction multiplier |
| Portfolio Manager | Track open/closed paper positions, virtual cash balance, position lifecycle | SQLAlchemy ORM; open on recommendation, close on market resolution |
| P&L Calculator | Mark positions to current market price, calculate ROI, win rate, daily returns | Runs on price refresh cycle; persists snapshots for chart history |
| Notification Service | Push Telegram messages for new recommendations and daily digest | `python-telegram-bot` async; triggered by pipeline and scheduler |
| FastAPI Backend | Serve read-only REST endpoints consumed by React dashboard | FastAPI + SQLAlchemy; no authentication needed for personal tool |
| React Frontend | Visualize markets, recommendations, portfolio, performance over time | Vite + Tailwind + Recharts; polls FastAPI |
| CLI Scripts | One-off scan + daily automated run entry points | `argparse` or `click`; invoke pipeline directly without web server |
| Scheduler | Trigger daily scan + notifications at configured time | APScheduler `BackgroundScheduler` or cron job via Windows Task Scheduler |

## Recommended Project Structure

```
polymarket_scout/
├── src/
│   ├── clients/                 # External API clients (pure I/O)
│   │   ├── gamma_client.py      # Gamma API: market discovery
│   │   ├── clob_client.py       # CLOB API: prices, order book, trades
│   │   └── claude_client.py     # Anthropic API: probability analysis
│   │
│   ├── models/                  # Pydantic + SQLAlchemy models
│   │   ├── domain.py            # Pydantic: Market, Recommendation, Position
│   │   └── db.py                # SQLAlchemy: ORM table definitions
│   │
│   ├── pipeline/                # Analysis pipeline (orchestration)
│   │   ├── market_filter.py     # Pre-screen markets before AI
│   │   ├── analyzer.py          # Claude probability estimation
│   │   ├── whale_tracker.py     # Large trade detection + signal
│   │   ├── signal_composer.py   # Combine signals into composite score
│   │   └── rules_engine.py      # Apply rules, decide recommendation
│   │
│   ├── trading/                 # Paper trading engine
│   │   ├── position_sizer.py    # Kelly Criterion sizing
│   │   ├── portfolio.py         # Open/close positions, balance
│   │   └── pnl.py               # Mark-to-market, ROI, win rate
│   │
│   ├── notifications/           # Telegram alert system
│   │   ├── telegram_bot.py      # Bot client, message send
│   │   └── formatters.py        # Format rec alerts, daily digest
│   │
│   ├── api/                     # FastAPI backend
│   │   ├── main.py              # App factory, CORS, startup
│   │   └── routes/
│   │       ├── markets.py       # GET /markets, /markets/{id}
│   │       ├── recommendations.py  # GET /recommendations
│   │       ├── portfolio.py     # GET /portfolio, /positions
│   │       └── performance.py   # GET /performance, /chart-data
│   │
│   ├── db/                      # Database layer
│   │   ├── session.py           # SQLAlchemy engine + session factory
│   │   ├── repositories.py      # CRUD functions per entity
│   │   └── migrations.py        # create_all() bootstrap
│   │
│   └── config.py                # RulesConfig dataclass + env loading
│
├── scripts/
│   ├── scan.py                  # One-off: scan + analyze + paper trade
│   ├── daily_run.py             # Scheduled: full pipeline + digest
│   └── update_prices.py         # Refresh open position prices
│
├── frontend/                    # React + Vite + Tailwind
│   ├── src/
│   │   ├── components/
│   │   │   ├── MarketTable.tsx
│   │   │   ├── RecommendationCard.tsx
│   │   │   ├── PortfolioView.tsx
│   │   │   └── PerformanceChart.tsx
│   │   ├── pages/
│   │   │   ├── Dashboard.tsx
│   │   │   └── WhaleActivity.tsx
│   │   └── api/
│   │       └── client.ts        # Typed fetch wrapper for FastAPI
│   └── vite.config.ts
│
├── data/
│   └── polymarket_scout.db      # SQLite file (gitignored)
│
├── tests/
│   ├── unit/
│   └── integration/
│
├── .env.example
└── pyproject.toml
```

### Structure Rationale

- **src/clients/:** Isolated I/O layer. Each client can be mocked independently in tests. Rate limiting and retry logic lives here, nowhere else.
- **src/pipeline/:** Pure orchestration — each module takes domain objects in and returns domain objects out. No I/O except via injected clients. Easy to unit test.
- **src/trading/:** Separate from pipeline. The paper trading engine is stateful (touches DB); the pipeline is stateless (pure analysis). This boundary prevents the analyzer from accidentally mutating portfolio state.
- **src/db/repositories.py:** All SQL lives here. API routes and pipeline functions call repository functions, never raw SQLAlchemy queries directly.
- **scripts/:** Entry points only. They import from src/ and wire up dependencies. Keep them thin (< 50 lines).
- **frontend/src/api/:** Typed fetch wrappers prevent API drift from silently breaking the UI.

## Architectural Patterns

### Pattern 1: Pipeline with Pre-Filter Gate

**What:** Run cheap filters (volume, liquidity, time-to-expiry) before invoking Claude. Claude API calls cost money and take time; filtering eliminates 80-90% of markets before the expensive step.

**When to use:** Any pipeline where one step has high cost (API rate limits, latency, money).

**Trade-offs:** Simple to implement; reduces cost dramatically; risk of overly aggressive filters discarding good markets (tune thresholds carefully).

**Example:**
```python
def run_pipeline(markets: list[Market], cfg: RulesConfig) -> list[Recommendation]:
    # Cheap: filter first
    candidates = [m for m in markets if market_filter.passes(m, cfg)]

    # Expensive: only analyze candidates
    analyses = [analyzer.analyze(m) for m in candidates]

    # Compose + apply rules
    signals = [signal_composer.compose(m, a) for m, a in zip(candidates, analyses)]
    return [rules_engine.evaluate(s, cfg) for s in signals if s is not None]
```

### Pattern 2: Dataclass Configuration

**What:** All tunable parameters (edge thresholds, position limits, Kelly fraction) live in a single `RulesConfig` dataclass with defaults. Scripts override specific fields via env vars or CLI args.

**When to use:** Personal tools with strategy parameters that need frequent tuning without code changes.

**Trade-offs:** Simple and type-safe; no web UI needed to adjust strategy; config is validated at startup.

**Example:**
```python
@dataclass
class RulesConfig:
    min_edge: float = 0.05          # 5% minimum edge
    min_liquidity_usd: float = 1000.0
    max_open_positions: int = 10
    kelly_fraction: float = 0.25    # Quarter Kelly
    min_confidence: float = 0.7     # Claude confidence score
    min_volume_24h: float = 500.0
    paper_starting_balance: float = 200.0
    max_position_pct: float = 0.10  # Max 10% of balance per trade
```

### Pattern 3: Repository Pattern for Database Access

**What:** All database reads/writes go through a `repositories.py` module with typed functions. Nothing outside `db/` constructs SQLAlchemy queries.

**When to use:** Projects where multiple entry points (API routes, CLI scripts, scheduler) all need database access.

**Trade-offs:** Adds a layer of indirection; makes testing easier (mock the repo, not SQLAlchemy); prevents query logic from scattering across codebase.

## Data Flow

### Scan Pipeline Flow (CLI or Scheduler)

```
scripts/scan.py
    │
    ▼
gamma_client.fetch_active_markets()
    │ List[RawMarket]
    ▼
market_filter.passes_criteria()           ← RulesConfig thresholds
    │ List[Market] (filtered ~10-20%)
    ▼
clob_client.get_prices(token_ids)         ← Bulk price fetch
    │ prices injected into Market objects
    ▼
whale_tracker.get_signal(market)          ← CLOB trade history
    │ WhaleSignal (direction, strength)
    ▼
analyzer.estimate_probability(market)     ← Claude API call (expensive)
    │ Analysis(probability, confidence, reasoning)
    ▼
signal_composer.compose(market, analysis, whale_signal)
    │ CompositeSignal(edge, composite_score)
    ▼
rules_engine.evaluate(signal, cfg)
    │ Recommendation | None
    ▼
repos.save_recommendation(rec)            ← DB write
    │
    ▼
position_sizer.calculate_stake(rec, balance)
    │ stake_usd
    ▼
portfolio.open_position(rec, stake)       ← DB write
    │
    ▼
notifications.send_alert(rec)             ← Telegram push (async)
```

### Price Refresh + P&L Flow (Scheduled)

```
scripts/update_prices.py
    │
    ▼
repos.get_open_positions()
    │ List[Position]
    ▼
clob_client.get_prices(token_ids)
    │ current prices
    ▼
pnl.mark_to_market(positions, prices)
    │ updates unrealized P&L
    ▼
repos.update_positions(positions)         ← DB write
    │
    ▼
pnl.calculate_portfolio_snapshot()
    │ PortfolioSnapshot (balance, roi, win_rate)
    ▼
repos.save_perf_snapshot(snapshot)        ← DB write (for chart history)
```

### Resolution Flow (On Market Expiry)

```
resolved = gamma_client.fetch_resolved_markets(open_position_ids)
    │
    ▼
portfolio.close_position(position, outcome)
    │ realized P&L, updates balance
    ▼
repos.mark_position_closed(position)
    │
    ▼
notifications.send_resolution_update(position)  ← optional Telegram
```

### API Request Flow (Dashboard)

```
React frontend
    │ GET /portfolio
    ▼
FastAPI route handler
    │
    ▼
repos.get_portfolio_summary()
    │ Portfolio (balance, positions, roi)
    ▼
Pydantic serialization → JSON response
    │
    ▼
React renders PortfolioView component
```

### Key Data Flows Summary

1. **Market discovery to recommendation:** Gamma API → filter → CLOB prices → whale signal → Claude analysis → composite score → rules check → recommendation saved
2. **Recommendation to position:** Recommendation → Kelly sizing → position opened → Telegram alert sent
3. **Ongoing position tracking:** Scheduler → CLOB prices → mark-to-market → P&L snapshot → chart data updated
4. **Dashboard reads:** FastAPI reads SQLite → JSON → React renders (no real-time push needed for v1; polling every 30s is sufficient)

## Scaling Considerations

| Scale | Architecture Adjustments |
|-------|--------------------------|
| Personal tool (1 user) | Monolith is perfect. SQLite handles hundreds of thousands of rows with no issues. APScheduler in-process is fine. |
| Small team (2-10 users) | Add PostgreSQL, add auth middleware to FastAPI, add user-scoped portfolios. SQLite write locking becomes a problem under concurrent writes. |
| Production service (100+ users) | Separate the analysis pipeline into a worker process (Celery + Redis), use PostgreSQL with connection pooling, add WebSocket for live dashboard updates instead of polling. |

### Scaling Priorities

1. **First bottleneck for this project:** Claude API rate limits and latency. The analyzer is the slow step. Mitigation: aggressive pre-filtering, async Claude calls with `asyncio.gather()`, caching analysis results per market per day.
2. **Second bottleneck (if scaling beyond personal):** SQLite write locking under concurrent access. Mitigation: switch to PostgreSQL, which is already excluded from scope for v1.

## Anti-Patterns

### Anti-Pattern 1: Calling Claude for Every Market

**What people do:** Pass all 500+ active Polymarket markets through Claude for analysis in one run.

**Why it's wrong:** Claude API calls cost $0.003–0.015 per call. 500 markets = $1.50–$7.50 per run, every run. Rate limits also slow this to 10–30 minutes per scan.

**Do this instead:** Apply the market filter first. Target < 20 candidates before hitting Claude. Use volume, liquidity, and time-to-expiry to eliminate 95% of markets upfront.

### Anti-Pattern 2: Storing Claude Reasoning in Application Logic

**What people do:** Parse the free-text reasoning from Claude to extract probability numbers with string matching or regex.

**Why it's wrong:** LLM output format is not stable. Minor model updates break parsing silently.

**Do this instead:** Use Claude's structured output (tool_use or JSON mode). Define a schema: `{"probability": float, "confidence": float, "reasoning": str}`. Validate with Pydantic before using any values.

### Anti-Pattern 3: Mixing Pipeline and Persistence

**What people do:** Have the analyzer function directly call `db.save_analysis()` while also doing Claude API calls.

**Why it's wrong:** Functions that do I/O and also call external APIs are hard to test, hard to retry on failure, and blur responsibility boundaries.

**Do this instead:** Analyzer returns a pure `Analysis` object. The pipeline orchestrator (in `scripts/scan.py` or a `pipeline/runner.py`) calls both the analyzer and the repository in sequence. Each function has one responsibility.

### Anti-Pattern 4: Blocking the FastAPI Event Loop

**What people do:** Run the analysis scan pipeline from inside a FastAPI background task or route handler.

**Why it's wrong:** The scan pipeline takes minutes. It blocks the API server for the dashboard, makes the UI unresponsive, and ties together two independent concerns.

**Do this instead:** Keep the scan pipeline as standalone CLI scripts (or APScheduler jobs) that run independently of the FastAPI server. FastAPI only reads from SQLite; it never runs the analysis pipeline.

### Anti-Pattern 5: Over-Engineering for v1

**What people do:** Add Redis for caching, Celery for task queues, WebSocket for live dashboard updates, Docker Compose with 4 services — before validating the strategy works.

**Why it's wrong:** This is a paper trading validation tool. The goal is to run for 2-4 weeks, prove the strategy has edge, then consider live trading. Operational complexity delays that validation.

**Do this instead:** Single Python process, SQLite, APScheduler (or Windows Task Scheduler + cron script), polling React dashboard. Add complexity only after the core loop is validated.

## Integration Points

### External Services

| Service | Integration Pattern | Notes |
|---------|---------------------|-------|
| Gamma API (`gamma-api.polymarket.com`) | REST GET, no auth, polling | Pagination required for full market list; `limit` + `offset` params. Filter server-side with `active=true`, `enableOrderBook=true`. |
| CLOB API (`clob.polymarket.com`) | REST GET, no auth for read endpoints | `/prices` accepts array of token IDs; use bulk endpoint to avoid per-market calls. Token IDs come from Gamma market data. |
| Claude API (Anthropic) | `anthropic` Python SDK, sync or async | Use `tool_use` or `response_format=json` for structured output. Always validate response schema before consuming probability value. |
| Telegram Bot API | `python-telegram-bot` async library | Store `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in `.env`. Use `bot.send_message()` with Markdown formatting. Fire-and-forget for alerts. |
| React Frontend | HTTP polling to FastAPI (localhost:8000) | Vite dev server proxies `/api` to FastAPI. CORS must be configured in FastAPI for `localhost:5173`. |

### Internal Boundaries

| Boundary | Communication | Notes |
|----------|---------------|-------|
| clients/ ↔ pipeline/ | Pydantic domain models passed as arguments | Clients own serialization/deserialization from JSON. Pipeline receives typed objects only. |
| pipeline/ ↔ trading/ | Recommendation dataclass | Pipeline produces recommendations; trading engine consumes them. No circular dependency. |
| pipeline/ ↔ db/ | Repository function calls | Pipeline calls `repos.save_*()`. Never imports SQLAlchemy models directly. |
| trading/ ↔ db/ | Repository function calls | Portfolio manager calls `repos.open_position()`, `repos.close_position()`. |
| api/ ↔ db/ | Repository function calls | FastAPI routes call `repos.get_*()` only. No writes from API layer in v1. |
| scripts/ ↔ everything | Direct imports, no message bus | Entry points wire up dependencies explicitly. Acceptable for personal tool scale. |
| notifications/ ↔ pipeline/ | Called after successful recommendation save | Notification is side-effect; if Telegram fails, log and continue — do not fail the pipeline. |

## Build Order (Phase Dependencies)

The components have strict dependencies that dictate build order:

```
Phase 1: Clients + Models
  gamma_client → clob_client → domain models
  (No DB, no Claude, just fetch + parse raw data)

Phase 2: Database Layer
  db/session → db/repositories → migrations
  (All other phases depend on this)

Phase 3: Analysis Pipeline
  market_filter → analyzer → whale_tracker → signal_composer → rules_engine
  (Depends on: Phase 1 clients, Phase 2 DB)

Phase 4: Paper Trading Engine
  position_sizer → portfolio → pnl
  (Depends on: Phase 2 DB, Phase 3 recommendations)

Phase 5: CLI Scripts + Scheduler
  scripts/scan → scripts/daily_run → scripts/update_prices
  (Depends on: Phases 1-4 all working together)

Phase 6: Notifications
  telegram_bot → formatters
  (Depends on: Phase 3 recommendations, can be added to Phase 5 scripts)

Phase 7: FastAPI Backend
  api/main → api/routes/*
  (Depends on: Phase 2 DB; reads-only, no dependency on pipeline)

Phase 8: React Frontend
  components → pages → api/client
  (Depends on: Phase 7 FastAPI running)
```

This order enables early validation: after Phase 5, you have a working end-to-end paper trading loop from the command line. Phases 6-8 add observability on top of an already-validated core.

## Sources

- [Polymarket Agents GitHub — official component architecture](https://github.com/Polymarket/agents)
- [Polymarket API Architecture, Endpoints, and Use Cases — Medium](https://medium.com/@gwrx2005/the-polymarket-api-architecture-endpoints-and-use-cases-f1d88fa6c1bf)
- [Polymarket Gamma Structure Documentation](https://docs.polymarket.com/developers/gamma-markets-api/gamma-structure)
- [Fully Autonomous Polymarket AI Trading Bot — component organization reference](https://github.com/dylanpersonguy/Fully-Autonomous-Polymarket-AI-Trading-Bot)
- [b1rdmania polymarket-ai-trading — FastAPI + SQLite + paper trading reference](https://github.com/b1rdmania/polymarket-ai-trading)
- [APScheduler Documentation](https://apscheduler.readthedocs.io/en/3.x/userguide.html)
- [py-clob-client — official Python CLOB client](https://github.com/Polymarket/py-clob-client)

---
*Architecture research for: Polymarket prediction market analysis and paper trading system*
*Researched: 2026-03-28*
