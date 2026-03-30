# Roadmap: Polymarket Smart Scout

## Overview

Build a personal prediction market research and paper trading system in seven phases. Phases 1-4 deliver the complete core loop — scanning Polymarket, analyzing markets with Claude AI, executing paper trades, and running from the command line — entirely without a UI. Phases 5-7 layer observability on top: Telegram alerts for real-time awareness, a FastAPI backend to expose data, and a React dashboard to visualize accumulated paper trading history. The system is fully functional and validating the strategy after Phase 4; Phases 5-7 make it easier to monitor.

## Phases

**Phase Numbering:**
- Integer phases (1, 2, 3): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

- [x] **Phase 1: Foundation** - Project scaffold, infrastructure cross-cuts, Polymarket API clients, and SQLite database with WAL mode (completed 2026-03-28)
- [x] **Phase 2: Analysis Pipeline** - Market filtering, Claude AI analysis with price-blind prompts, whale tracking, signal composition, and rules engine (completed 2026-03-28)
- [x] **Phase 3: Paper Trading Engine** - Automated paper trade execution, portfolio management, P&L tracking, slippage modeling, and AI calibration logging (completed 2026-03-29)
- [x] **Phase 4: CLI and Scheduler** - End-to-end runnable scripts wiring all pipeline phases into one-off and daily automated runs (completed 2026-03-29)
- [x] **Phase 5: Telegram Notifications** - Real-time recommendation alerts and daily performance digest via Telegram bot (completed 2026-03-29)
- [x] **Phase 6: FastAPI Backend** - Read-only REST API exposing markets, recommendations, portfolio, and performance data (completed 2026-03-29)
- [x] **Phase 7: React Dashboard** - Visual dashboard with markets table, recommendation history, portfolio P&L chart, whale panel, and calibration chart (completed 2026-03-29)
- [x] **Phase 8: Fix CalibrationChart Scale Mismatch** - Normalize avg_predicted from 0-100 to 0-1 scale so calibration chart renders correctly (gap closure) (completed 2026-03-29)
- [x] **Phase 9: Fix 409 Scan Conflict UX** - Surface HTTP 409 errors in fetch client so scan button shows conflict message instead of freezing (gap closure) (completed 2026-03-29)

## Phase Details

### Phase 1: Foundation
**Goal**: A working project scaffold with typed API clients for Polymarket data and a persistent SQLite database — every downstream phase receives clean, typed data and writes to a properly configured database.
**Depends on**: Nothing (first phase)
**Requirements**: INFRA-01, INFRA-02, INFRA-03, INFRA-04, INFRA-05, INFRA-06, DATA-01, DATA-02, DATA-03, DATA-04
**Success Criteria** (what must be TRUE):
  1. Running `python -c "from scout.clients import gamma, clob"` succeeds and both clients can fetch live market data from Polymarket APIs without errors
  2. The Gamma client returns a typed list of active markets filtered by volume, liquidity, and hours-to-expiry thresholds
  3. The CLOB client returns midpoint prices via `/midpoint` and `/prices` endpoints (never `/book`) for a given market token ID
  4. SQLite database initializes with WAL mode and a 30-second busy timeout; all domain tables exist after `python -m scout.db.init`
  5. `.env.example` exists with all required keys documented; `.env` is listed in `.gitignore`; all file paths in code use `pathlib`
**Plans:** 3/3 plans complete
Plans:
- [ ] 01-01-PLAN.md — Project scaffold, config, logging, retry utilities
- [ ] 01-02-PLAN.md — Gamma and CLOB API clients with typed models
- [ ] 01-03-PLAN.md — SQLAlchemy database models, WAL engine, init script

### Phase 2: Analysis Pipeline
**Goal**: A stateless, testable analysis pipeline that filters markets, estimates true probability via Claude using a price-blind two-phase prompt, tracks whale activity, composes a composite signal score, and evaluates markets against a configurable rules engine.
**Depends on**: Phase 1
**Requirements**: AI-01, AI-02, AI-03, AI-04, AI-05, WHALE-01, WHALE-02, WHALE-03, RULES-01, RULES-02, RULES-03, RULES-04
**Success Criteria** (what must be TRUE):
  1. Given a filtered market, Claude returns a structured JSON response with probability estimate (0-100), confidence (LOW/MEDIUM/HIGH), reasoning, risks, and recommended side — with no market price in the Phase 1 prompt
  2. Markets where Claude returns LOW confidence are skipped and logged; only MEDIUM/HIGH confidence results proceed to edge calculation
  3. Edge is calculated as `AI probability - market price - taker fee (0.1-0.2%)`; negative or below-threshold edges produce no recommendation
  4. The whale tracker identifies trades over $10K in a market and returns a directional signal when multiple large traders align
  5. The rules engine evaluates a recommendation against `RulesConfig` and returns a structured PASS result or a FAIL result listing every rule that failed
**Plans:** 3/3 plans complete
Plans:
- [x] 02-01-PLAN.md — Edge calculation, rules engine with Kelly sizing, CLI bridge commands
- [x] 02-02-PLAN.md — Whale tracker with Data API integration, composite scoring
- [x] 02-03-PLAN.md — Claude runner, prompt templates, analysis pipeline orchestrator

### Phase 3: Paper Trading Engine
**Goal**: An automated paper trading engine that executes trades when recommendations pass rules, manages a virtual $200 portfolio, marks positions to market on each run, settles resolved markets, models slippage, and logs AI estimates for calibration.
**Depends on**: Phase 2
**Requirements**: PAPER-01, PAPER-02, PAPER-03, PAPER-04, PAPER-05, PAPER-06, PAPER-07, CAL-01, CAL-02
**Success Criteria** (what must be TRUE):
  1. When a recommendation passes all rules, a paper trade is recorded in the database with entry price (including slippage), size, shares, timestamp, and market ID — and portfolio balance decrements accordingly
  2. Running the mark-to-market update refreshes all open position values and unrealized P&L using current midpoint prices
  3. When a market resolves, the system detects resolution, calculates realized P&L (win or loss), closes the position, and increments portfolio balance correctly
  4. Position size is calculated using 0.25x Kelly Criterion, capped at `RulesConfig.max_position_pct` of current balance — never exceeds the hard cap regardless of Kelly output
  5. A portfolio snapshot (balance, unrealized P&L, realized P&L, ROI, win rate) is stored after each run; calibration bucket metrics are computable from logged AI estimates vs outcomes
**Plans:** 3 plans (2 complete, 1 gap closure)
Plans:
- [x] 03-01-PLAN.md — Slippage model, paper trade executor, balance management, calibration log creation
- [x] 03-02-PLAN.md — Mark-to-market, settlement, portfolio snapshots, calibration metrics
- [ ] 03-03-PLAN.md — Gap closure: add fetch_market_by_condition to GammaClient and winning_outcome to Market model

### Phase 4: CLI and Scheduler
**Goal**: A complete, runnable end-to-end paper trading loop accessible from the command line and schedulable for unattended daily runs — the first phase where the system can actually be operated and the strategy validated.
**Depends on**: Phase 3
**Requirements**: CLI-01, CLI-02, CLI-03
**Success Criteria** (what must be TRUE):
  1. `python scripts/scan_markets.py` completes without error, prints a table of filtered markets with edge scores, and writes results to SQLite
  2. `python scripts/run_daily.py` runs the full pipeline (scan → filter → enrich → analyze → recommend → paper trade → update P&L) and exits cleanly, with all results persisted
  3. `python scripts/setup_telegram.py` guides through Telegram bot token and chat ID configuration and validates the connection before saving to `.env`
**Plans:** 2/2 plans complete
Plans:
- [ ] 04-01-PLAN.md — Core CLI subcommands (scan, trade, update-portfolio, run-daily), Rich display, wrapper scripts
- [ ] 04-02-PLAN.md — APScheduler daemon (start/stop/status), Telegram setup wizard

### Phase 5: Telegram Notifications
**Goal**: Real-time Telegram alerts for new recommendations and a daily digest summarizing portfolio performance — adding awareness of the system's activity without needing to check the terminal.
**Depends on**: Phase 4
**Requirements**: NOTIF-01, NOTIF-02
**Success Criteria** (what must be TRUE):
  1. When a new recommendation is generated and passes rules, a Telegram message arrives within the same scan run containing the market question, side, entry price, edge, and position size
  2. The daily digest Telegram message contains open position count, day P&L, total P&L, ROI percentage, and win rate — and sends even when no new recommendations were generated
  3. Telegram failures (network error, rate limit) are logged and do not cause the pipeline to fail or skip any step
**Plans:** 1/1 plans complete
Plans:
- [ ] 05-01-PLAN.md — TelegramNotifier class with recommendation alerts and daily digest, wired into daily pipeline

### Phase 6: FastAPI Backend
**Goal**: A read-only FastAPI server exposing all portfolio, market, and performance data from SQLite — enabling the React dashboard and curl-based manual inspection.
**Depends on**: Phase 3
**Requirements**: API-01, API-02, API-03, API-04, API-05, API-06
**Success Criteria** (what must be TRUE):
  1. `GET /api/markets` returns a JSON list of scanned markets with edge scores, prices, volume, and liquidity; `GET /api/recommendations` returns active and historical recommendations
  2. `GET /api/portfolio` returns current portfolio state (balance, positions, unrealized P&L); `GET /api/portfolio/history` returns time-series snapshots for chart rendering
  3. `GET /api/performance` returns win rate, average edge, ROI, and calibration data; `POST /api/scan` triggers a one-off scan run and returns immediately (non-blocking)
  4. All endpoints respond with correct CORS headers for `localhost:5173`; no endpoint triggers pipeline writes except `POST /api/scan`
**Plans:** 2/2 plans complete
Plans:
- [ ] 06-01-PLAN.md — FastAPI app factory, Pydantic response models, all GET endpoints (markets, recommendations, portfolio, history, performance, whales)
- [ ] 06-02-PLAN.md — POST /api/scan trigger with background task, scan status endpoint, scout serve CLI command

### Phase 7: React Dashboard
**Goal**: A visual dashboard showing scanned markets, active recommendations, paper portfolio performance, whale activity, and AI calibration accuracy — making it easy to review strategy health at a glance after paper trading data has accumulated.
**Depends on**: Phase 6
**Requirements**: DASH-01, DASH-02, DASH-03, DASH-04, DASH-05, DASH-06, CAL-03
**Success Criteria** (what must be TRUE):
  1. The markets table displays all scanned markets with edge scores, prices, volume, and liquidity; rows with positive edges are visually distinguishable
  2. The recommendations panel shows active recommendations with AI reasoning summary and composite scores; resolved recommendations show realized P&L outcome
  3. The portfolio panel shows current balance, open positions with unrealized P&L, and overall ROI; the Recharts performance chart renders cumulative ROI over time as a line chart
  4. The whale activity panel shows recent large trades ($10K+) and whether whale direction aligns with the system's recommendation on that market
  5. The calibration chart shows AI-predicted probability buckets on the x-axis against actual outcome frequency on the y-axis, making overconfidence or underconfidence visible
**Plans:** 3/3 plans complete
Plans:
- [ ] 07-01-PLAN.md — Vite scaffold, TypeScript types, API client, layout skeleton with portfolio stat cards
- [ ] 07-02-PLAN.md — Markets table, recommendations panel, whale panel, open positions panel
- [ ] 07-03-PLAN.md — P&L chart, calibration chart, scan button with polling

### Phase 8: Fix CalibrationChart Scale Mismatch
**Goal**: Normalize calibration data so the dashboard chart renders AI-predicted vs actual probability correctly — closing the last blocker gap from the v1.0 milestone audit.
**Depends on**: Phase 7
**Requirements**: CAL-03, DASH-06
**Gap Closure:** Closes gaps from audit
**Success Criteria** (what must be TRUE):
  1. `GET /api/performance` returns `avg_predicted` values in the 0-1 range (not 0-100)
  2. CalibrationChart scatter dots render within the visible [0,1] domain on both axes
**Plans:** 1/1 plans complete
Plans:
- [ ] 08-01-PLAN.md — Normalize avg_predicted in calibration.py compute_buckets(), update tests

### Phase 9: Fix 409 Scan Conflict UX
**Goal**: Surface HTTP error responses (especially 409 conflicts) to the dashboard UI so the scan button shows a meaningful error instead of silently freezing.
**Depends on**: Phase 7
**Requirements**: API-06, DASH-04
**Gap Closure:** Closes gaps from audit
**Success Criteria** (what must be TRUE):
  1. `client.ts` throws on non-2xx HTTP responses with the status code attached
  2. When a 409 conflict occurs during scan, the UI displays an error message and resets the button state
Plans:
- [ ] 09-01-PLAN.md — Add error handling in client.ts, update useScan.ts 409 path

## Progress

**Execution Order:**
Phases execute in numeric order: 1 → 2 → 3 → 4 → 5 → 6 → 7

Note: Phase 6 depends on Phase 3 (not Phase 5) — it can be built in parallel with Phase 5 if desired, but the default order is sequential.

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Foundation | 3/3 | Complete    | 2026-03-28 |
| 2. Analysis Pipeline | 3/3 | Complete    | 2026-03-28 |
| 3. Paper Trading Engine | 2/3 | Gap closure | 2026-03-29 |
| 4. CLI and Scheduler | 2/2 | Complete   | 2026-03-29 |
| 5. Telegram Notifications | 1/1 | Complete   | 2026-03-29 |
| 6. FastAPI Backend | 2/2 | Complete   | 2026-03-29 |
| 7. React Dashboard | 3/3 | Complete   | 2026-03-29 |
| 8. Fix CalibrationChart Scale | 1/1 | Complete   | 2026-03-29 |
| 9. Fix 409 Scan Conflict UX | 1/1 | Complete   | 2026-03-29 |
