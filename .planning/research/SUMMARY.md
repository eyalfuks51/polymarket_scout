# Project Research Summary

**Project:** Polymarket Scout
**Domain:** Prediction market analysis and paper trading system
**Researched:** 2026-03-28
**Confidence:** HIGH

## Executive Summary

Polymarket Scout is a personal AI-backed prediction market analysis tool that scans Polymarket for mispriced markets, estimates true probability via Claude, and executes paper trades to validate the strategy before any real capital is deployed. The research confirms this is a well-understood problem space with multiple open-source reference implementations and a clear build pattern: a layered pipeline (API ingestion → market filtering → AI analysis → signal composition → rules engine → paper trading) backed by SQLite, exposed through FastAPI and Telegram, and optionally visualized in a React dashboard. The core loop — scan, analyze, paper-trade, track — can be validated entirely from the command line and should be before building any UI.

The recommended approach is Python 3.12 for the backend using the official `py-clob-client` and `httpx` for Polymarket APIs, `anthropic` SDK for Claude AI analysis, SQLAlchemy 2.0 + SQLite for persistence, FastAPI for the REST API, and React 19 + Vite 8 + Recharts for the optional dashboard. All versions are confirmed current as of March 2026. The build order should follow strict dependency layering: API clients first, then DB layer, then pipeline, then paper trading engine, then CLI scripts, and only then notifications and dashboard. This order means a fully working paper trading loop is live after Phase 5, with Phases 6-8 adding observability on top of something already proven.

The two highest-impact risks are LLM anchoring (Claude's estimates cluster near market prices when prices are included in the prompt, producing false edges) and thin-market edge mirages (apparent mispricing in illiquid markets is spread, not alpha). Both are prevented architecturally: split the probability estimation prompt into a price-blind phase, and apply hard liquidity filters before any AI call. A third structural risk — SQLite locking under concurrent FastAPI + scheduler writes — is prevented by enabling WAL mode at DB creation. All three must be addressed in the first two phases of the build, not retrofitted.

---

## Key Findings

### Recommended Stack

The stack is primarily constrained by project requirements (Python + FastAPI + React + Claude API), and the research confirms these constraints align well with ecosystem standards. The official Polymarket Python SDKs target Python, `httpx` is used in the official Polymarket agents repo, and the entire React ecosystem has settled on Vite 8 + Tailwind 4 as the default setup. One version compatibility constraint to observe: `python-telegram-bot 22.x` pins `httpx` to `>=0.27,<0.29` — all httpx usage in the project must stay within this range to avoid dependency conflicts.

The only non-obvious stack decision is APScheduler 3.x over Celery for the daily scan scheduler. Celery requires a Redis or RabbitMQ broker and is massively over-engineered for one scheduled job on a personal tool. APScheduler's `BackgroundScheduler` runs in-process alongside FastAPI with zero operational overhead. Stay on APScheduler 3.x stable — APScheduler 4.x is alpha with a redesigned API.

**Core technologies:**
- Python 3.12 + uv: backend runtime and package management — avoid 3.13 until ecosystem catches up
- py-clob-client 0.34.6: official Polymarket CLOB SDK for prices and whale trade data (read-only, no auth needed in Phase 1)
- httpx >=0.27,<0.29: Gamma API client — matches python-telegram-bot's pinned range
- anthropic 0.86.0: Claude AI integration — use `tool_use` structured output, never free-text parsing
- FastAPI 0.135.2 + SQLAlchemy 2.0.48 + pydantic 2.x: backend API, ORM, and validation
- pydantic-settings 2.13.1: typed config management from `.env` (replaces plain python-dotenv for app config)
- python-telegram-bot 22.7: notifications — async v22 API only; all pre-2022 docs describe the wrong API
- APScheduler 3.11.2: daily scan scheduler — BackgroundScheduler, not Celery
- React 19.2.4 + Vite 8 + Tailwind CSS 4 + Recharts 3.8.1: dashboard frontend
- pytest 8.x + pytest-asyncio 0.23.x: tests for pure functions (Kelly math, rules engine, P&L calculations)

### Expected Features

The feature research identified a clear dependency chain: the entire system flows from market scanning through filtering through AI analysis through edge scoring through rules evaluation through paper trade execution. Nothing downstream works without the upstream step. The MVP is the full chain end-to-end, not a subset of it.

The competitive landscape (PolySimulator, Polywhaler, dylanpersonguy's AI bot) confirms the feature set is well-established. This tool's differentiation is Claude single-model structured analysis + fractional Kelly sizing + configurable rules engine + free Telegram alerts — a simpler, more focused version of the open-source AI trading bot reference implementations.

**Must have (table stakes):**
- Market scanner with Gamma API polling and quality pre-filter (volume, liquidity, expiry) — nothing else runs without this
- AI probability estimation via Claude with structured confidence output — core value proposition
- Edge calculation (AI probability vs. market price) with configurable minimum threshold
- Rules engine with dataclass-based configurable parameters — prevents bad trades, enables strategy tuning
- Paper trade execution with fractional Kelly sizing — validates the strategy
- Portfolio P&L tracker with open/closed positions and balance — measures whether the strategy works
- Resolved market settlement and P&L finalization — closes the feedback loop
- Telegram new-recommendation alerts — real-time awareness
- CLI scripts for one-off scan and daily automated run
- FastAPI backend exposing portfolio and market data

**Should have (competitive):**
- Whale activity tracking via CLOB API trade history — adds signal conviction, feeds composite score
- Composite signal scoring (edge + confidence + whale alignment) — single actionable number
- React dashboard (markets table, portfolio summary, P&L chart) — visual summary after data accumulates
- Daily Telegram performance digest — periodic summary without dashboard polling
- Performance attribution by market category — identifies where the strategy wins
- Win rate and ROI trend chart via Recharts — distinguishes skill from luck over time

**Defer (v2+):**
- Live trading with real money — requires proven paper trading ROI over 2-4 weeks minimum
- Historical backtesting — Polymarket data is sparse; forward testing via paper trades is the right validation method
- Cross-platform arbitrage detection (Kalshi) — requires legal review, significant scope expansion
- Mobile app or PWA — localhost dashboard is sufficient for a personal tool

### Architecture Approach

The system is structured as a layered monolith with clearly separated concerns: API clients handle all I/O and return typed Pydantic models; a pipeline layer (market filter → analyzer → whale tracker → signal composer → rules engine) does pure analysis with no side effects; a separate trading layer handles stateful portfolio operations; a repository layer owns all SQL; and FastAPI + React sit on top reading from SQLite. The pipeline and FastAPI server are completely decoupled — FastAPI only reads from the database and never triggers analysis runs. Analysis runs happen via CLI scripts or APScheduler, never from within a route handler.

**Major components:**
1. Gamma API Client + CLOB API Client — all external I/O, isolated and mockable, retry logic lives here only
2. Market Filter + Claude Analyzer + Whale Tracker + Signal Composer + Rules Engine — stateless analysis pipeline, pure functions
3. Position Sizer + Portfolio Manager + P&L Calculator — stateful paper trading engine, all DB writes
4. SQLite via SQLAlchemy 2.0 + repositories.py — single source of truth, WAL mode required from creation
5. Notification Service (Telegram) — side-effect only, failure must not fail the pipeline
6. FastAPI backend (read-only routes) + React frontend — dashboard, decoupled from scan pipeline

### Critical Pitfalls

1. **LLM price anchoring** — Claude's probability estimate is meaningless as an edge signal if the market price is included in the analysis prompt. Use a two-phase prompt design: Phase 1 gives Claude only the question, resolution criteria, and news context (no price); Phase 2 optionally presents the price for market-wisdom adjustment. Use Phase 1 as the primary edge signal. Verified finding from arXiv research on LLM anchoring bias.

2. **Thin market edge mirage** — Markets under $10K 24h volume show 61% accuracy (near coin-flip). The apparent edge in illiquid markets is spread and noise, not exploitable alpha. Apply hard minimum filters ($10K volume, $5K order book depth, >7 days to expiry) as the very first pipeline step before any AI calls.

3. **Kelly overbetting on miscalibrated AI estimates** — LLM probability estimates carry ±5–15 percentage point calibration errors. Full-Kelly on a miscalibrated edge recommendation produces positions 2-4x too large. Use Quarter-Kelly (0.25x multiplier), cap at 5-10% of balance hard maximum, and apply a confidence discount to the edge before sizing. Never let the formula override the hard cap.

4. **SQLite locking under concurrent writes** — FastAPI async writes and APScheduler background writes arriving simultaneously produce `OperationalError: database is locked` and silently drop scan results. Enable WAL mode (`PRAGMA journal_mode=WAL`) and a 30-second busy timeout at connection creation. This must be done in the database layer phase before any concurrent code runs against it.

5. **CLOB `/book` endpoint returns stale ghost-market data** — `get_order_book()` is confirmed to return cached snapshots with 0.01 bid / 0.99 ask on active markets (py-clob-client issue #180). Use `/midpoint` or `/prices` endpoints for all pricing and edge detection. Use the order book only for depth visualization, and validate it against `/midpoint` before trusting spread calculations.

---

## Implications for Roadmap

Based on research, suggested phase structure:

### Phase 1: Project Foundation and API Clients
**Rationale:** All downstream components require typed, working API clients. Building clients first with proper retry logic, pagination, and Pydantic models means every subsequent phase receives clean data. This phase also sets up the project scaffold, secret management, and SQLite with WAL mode — all of which must be done before any other code is written.
**Delivers:** Working Gamma API client (market discovery with pagination), CLOB API client (prices and trade data), domain Pydantic models, SQLite DB with WAL mode enabled, `.env` / `.gitignore` / `pyproject.toml` setup.
**Addresses:** Market list and filtering prerequisites; CLOB price data for edge calculation.
**Avoids:** API key committed to Git (Pitfall 7), CLOB ghost-market data (Pitfall 2), Windows path breakage (Pitfall 9), SQLite locking (Pitfall 6 — WAL mode set here).

### Phase 2: Market Filter and Analysis Pipeline
**Rationale:** The pre-filter gate is the highest-leverage component in the system — it eliminates 90% of markets before expensive Claude API calls. Building the filter before the analyzer enforces the correct architecture pattern and prevents the anti-pattern of calling Claude for all markets. The analysis pipeline must be built as pure stateless functions to enable testing and retry isolation.
**Delivers:** Market quality filter (volume, liquidity, expiry thresholds), Claude analyzer with two-phase prompt design (price-blind phase 1), whale tracker signal, signal composer, rules engine with RulesConfig dataclass.
**Addresses:** AI probability estimation, edge calculation, composite scoring, configurable rules engine.
**Avoids:** LLM price anchoring (Pitfall 1 — two-phase prompt design), thin market false edges (Pitfall 8 — filter applied first), over-calling Claude (Architecture Anti-Pattern 1).

### Phase 3: Paper Trading Engine and Portfolio Management
**Rationale:** The paper trading engine is the primary validation mechanism — it is the reason the project exists. It must be built after the analysis pipeline produces recommendations, and it must include slippage modeling from the start (adding it later means historical paper P&L is unreliable). Kelly sizing must be capped immediately to prevent overbetting.
**Delivers:** Position sizer with fractional Kelly and hard position cap, portfolio manager (open/close positions, balance tracking), P&L calculator (mark-to-market, ROI, win rate), resolved market settlement, performance snapshot persistence for chart history.
**Addresses:** Paper trade execution, portfolio P&L tracking, resolved market settlement, Kelly criterion sizing, win rate and ROI tracking.
**Avoids:** Kelly overbetting (Pitfall 5 — 0.25x fraction + hard cap), instant-fill assumption (Pitfall 4 — slippage model from day 1), missing settlement (FEATURES.md dependency: P&L meaningless without resolution).

### Phase 4: CLI Scripts and Scheduler
**Rationale:** This phase wires Phases 1-3 together into a complete, runnable end-to-end loop. After this phase the core paper trading system is fully functional from the command line. This is the first phase where the system can be actually run and validated. The scheduler enables unattended daily runs without any dashboard required.
**Delivers:** `scripts/scan.py` (one-off scan + paper trade), `scripts/update_prices.py` (mark-to-market refresh), `scripts/daily_run.py` (full pipeline), APScheduler integration for automated daily runs.
**Addresses:** CLI script requirement, daily automated scan.
**Avoids:** Blocking the FastAPI event loop (Architecture Anti-Pattern 4 — pipeline only runs from CLI, never from API routes).

### Phase 5: Telegram Notifications
**Rationale:** Telegram alerts can be added once the pipeline produces real recommendations. Built after the pipeline so there is real data to notify about. Must be built with rate limiting and batching from the start to prevent bot throttling.
**Delivers:** Telegram bot setup, new-recommendation alerts (max 5 immediate per scan run), daily performance digest, resolution updates.
**Addresses:** Telegram notification requirement, daily digest.
**Avoids:** Telegram flooding (Pitfall 10 — rate limiting and batched digest built in from the start).

### Phase 6: FastAPI Backend
**Rationale:** FastAPI is purely an observation layer — it reads from SQLite and serves data to the dashboard. It can be built independently of the pipeline (no dependency on Phases 2-4 except the DB schema). Build it after Phases 1-4 so there is real data in SQLite to expose and test the endpoints against.
**Delivers:** `GET /markets`, `GET /recommendations`, `GET /portfolio`, `GET /positions`, `GET /performance`, `GET /chart-data` endpoints; CORS configured for localhost:5173; read-only in v1.
**Addresses:** FastAPI backend requirement, dashboard data API.
**Uses:** SQLAlchemy 2.0, FastAPI 0.135.2, pydantic 2.x serialization.
**Avoids:** FastAPI as a scan trigger (it is never a write path for analysis results).

### Phase 7: React Dashboard
**Rationale:** The dashboard is the last piece because it has the highest observability value only after paper trading history has accumulated. Building it last means there is 1-2 weeks of real data to visualize. The dashboard is a personal tool UI — keep it simple (4 components, 2 pages) and resist scope creep.
**Delivers:** Markets table, recommendation history, portfolio summary view, P&L trend chart (Recharts), whale activity panel.
**Addresses:** React dashboard, P&L trend chart, performance visualization.
**Uses:** React 19, Vite 8, Tailwind CSS 4, Recharts 3.8.1.
**Avoids:** Over-engineering for v1 (Architecture Anti-Pattern 5 — no WebSocket, no real-time push, polling every 30s is sufficient).

### Phase Ordering Rationale

- **Phases 1-4 form the core loop** — the system is end-to-end functional after Phase 4 with no UI required. This mirrors the architecture's build order exactly and ensures early validation of the strategy.
- **Phase 2 splits cleanly from Phase 1** — clients can be built and tested with real API calls before any analysis logic exists, making debugging straightforward.
- **Phase 3 requires Phase 2** — the paper trading engine needs recommendations from the pipeline to have anything to act on.
- **Phase 5 (Telegram) is intentionally before Phase 6 (FastAPI)** — notifications are more immediately useful for a daily-use tool than a local dashboard, and they can be added to Phase 4 scripts with minimal coupling.
- **Phase 6 (FastAPI) before Phase 7 (React)** — React depends on working API endpoints; FastAPI can be built and tested independently with curl/httpie.
- **The architecture enforces a hard boundary** between the scan pipeline (CLI + scheduler) and the API server (FastAPI). This is the single most important architectural decision and must be reflected in the roadmap.

### Research Flags

Phases likely needing deeper research during planning:
- **Phase 2 (Analysis Pipeline):** The two-phase prompt design for LLM probability estimation is documented in research but the exact prompt structure, context format, and Claude tool-use schema need to be designed during planning. The whale signal weighting formula also needs specific parameter values.
- **Phase 3 (Paper Trading):** Slippage model formula parameters (what fraction of spread to apply, how to estimate fill impact) need validation against real Polymarket order book depth data.
- **Phase 6 (FastAPI):** Pagination strategy for performance history endpoints needs design — the query patterns for cumulative P&L chart data may need specific index design.

Phases with standard patterns (skip research-phase):
- **Phase 1 (API Clients):** Gamma API and CLOB API are fully documented with official Python SDKs and reference implementations. httpx + Pydantic pattern is standard.
- **Phase 4 (CLI Scripts):** APScheduler BackgroundScheduler + argparse is a standard pattern with no surprises. APScheduler docs are comprehensive.
- **Phase 5 (Telegram):** python-telegram-bot 22.x async API is well-documented; send-only bot pattern is simple.
- **Phase 7 (React Dashboard):** React 19 + Vite 8 + Tailwind 4 + Recharts is a standard SPA pattern. No novel architecture needed.

---

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | HIGH | All versions verified against PyPI/npm as of 2026-03-28; compatibility matrix confirmed; official Polymarket repos used as reference |
| Features | HIGH | Multiple open-source reference implementations reviewed; competitor feature analysis confirmed table stakes; dependency chain verified against real API capabilities |
| Architecture | HIGH | Official Polymarket agents repo and two community reference implementations reviewed; component boundaries match canonical pipeline patterns for this type of system |
| Pitfalls | HIGH | Critical pitfalls verified against official GitHub issues (py-clob-client #180, #292), arXiv LLM anchoring research, and SQLite WAL mode documentation; not speculative |

**Overall confidence:** HIGH

### Gaps to Address

- **Claude prompt structure:** The research confirms the two-phase price-blind prompt pattern is necessary but does not specify the exact prompt text, context fields, or `tool_use` schema. This needs to be designed in Phase 2 planning and validated empirically in the first week of paper trading by checking if AI estimates diverge meaningfully from market prices.
- **Gamma API rate limits:** The Polymarket rate limits documentation covers CLOB endpoints; Gamma API rate limits are less clearly documented. The safe assumption is to add standard exponential backoff via `tenacity` and paginate conservatively (100 markets per page, 1-second delay between pages). Validate in Phase 1 implementation.
- **Slippage model calibration:** The paper recommends modeling fill slippage as `midpoint + (X / D) * spread` or a flat 0.5-1% penalty. The right value depends on typical Polymarket order book depth for the filtered market set. This should be a configurable parameter in `RulesConfig` with a conservative default (1%) that can be tuned after observing real order book data in Phase 1.
- **Kelly calibration period:** The research recommends starting at 0.25x Kelly and tuning upward. The decision criteria for when/whether to increase the multiplier should be defined during Phase 3 planning — likely tied to minimum resolved trades (e.g., 20+ resolved positions with positive expected value).

---

## Sources

### Primary (HIGH confidence)
- [Polymarket/py-clob-client GitHub](https://github.com/Polymarket/py-clob-client) — CLOB API client, confirmed issues #180 (stale book) and #292 (WebSocket freeze)
- [Polymarket/agents GitHub](https://github.com/Polymarket/agents) — official component architecture, httpx for Gamma API, reference implementation patterns
- [Polymarket CLOB Docs](https://docs.polymarket.com/developers/CLOB/introduction) — endpoint auth requirements, rate limits, token ID mapping
- [Polymarket Gamma Docs](https://docs.polymarket.com/developers/gamma-markets-api/gamma-structure) — market structure, pagination, filter params
- [anthropic PyPI](https://pypi.org/project/anthropic/) — v0.86.0, Mar 18, 2026
- [python-telegram-bot PyPI](https://pypi.org/project/python-telegram-bot/) — v22.7, Mar 16, 2026
- [FastAPI PyPI](https://pypi.org/project/fastapi/) — v0.135.2 confirmed
- [SQLAlchemy GitHub releases](https://github.com/sqlalchemy/sqlalchemy/releases) — v2.0.48 stable, v2.1.0b1 beta (avoid)
- [React npm](https://www.npmjs.com/package/react) — v19.2.4
- [arXiv 2412.06593](https://arxiv.org/html/2412.06593v1) — LLM anchoring bias research
- [SQLite WAL Mode Documentation](https://www.sqlite.org/wal.html) — WAL mode and busy timeout behavior

### Secondary (MEDIUM confidence)
- [dylanpersonguy/Fully-Autonomous-Polymarket-AI-Trading-Bot](https://github.com/dylanpersonguy/Fully-Autonomous-Polymarket-AI-Trading-Bot) — component organization, Kelly sizing reference
- [b1rdmania/polymarket-ai-trading](https://github.com/b1rdmania/polymarket-ai-trading) — FastAPI + SQLite + paper trading reference
- [PolySimulator](https://polysimulator.com) — competitor paper trading feature set
- [Polywhaler / Prediedge](https://polymark.et/product/prediedge) — competitor whale tracking feature set
- [Polymarket Accuracy Report 2026](https://www.tradetheoutcome.com/polymarket-accuracy-report-data/) — thin market accuracy data (61% under $100K volume)
- [Kelly Criterion for Polymarket](https://www.mintlify.com/joicodev/polymarket-bot/risk/kelly-criterion) — Kelly formula and fractional Kelly rationale
- [Paper Trading vs Live Trading: Slippage Analysis](https://markrbest.github.io/paper-vs-live/) — slippage modeling approaches

### Tertiary (LOW confidence)
- [Best Polymarket Analysis Tools 2026 (Medium)](https://prediction-market.medium.com/best-polymarket-analysis-tools-2026-the-6-800-mistake-that-led-me-to-the-only-stack-that-actually-68d082aafa7a) — market landscape overview; single author, verify independently
- [The Complete Polymarket Playbook (Medium/The Capital)](https://medium.com/thecapital/the-complete-polymarket-playbook-finding-real-edges-in-the-9b-prediction-market-revolution-a2c1d0a47d9d) — strategy guidance; useful directionally but not independently verified

---

*Research completed: 2026-03-28*
*Ready for roadmap: yes*
