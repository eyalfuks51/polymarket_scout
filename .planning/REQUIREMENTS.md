# Requirements: Polymarket Smart Scout

**Defined:** 2026-03-28
**Core Value:** Detect profitable edges in Polymarket by comparing AI probability estimates to market prices, and prove the strategy works through paper trading before going live.

## v1 Requirements

### Data & Scanning

- [x] **DATA-01**: System scans Gamma API for active, non-closed markets on a configurable interval
- [x] **DATA-02**: System filters markets by minimum volume, minimum liquidity, and minimum hours to expiry before further analysis
- [x] **DATA-03**: System stores scanned market data in SQLite (question, description, category, prices, volume, liquidity, end date)
- [x] **DATA-04**: System uses `/midpoint` and `/price` CLOB endpoints for pricing (not `/book` which returns stale data)

### AI Analysis & Edge Detection

- [x] **AI-01**: System sends market context to Claude API using a two-phase price-blind prompt (estimate probability first, then compare to market price) to avoid anchoring bias
- [x] **AI-02**: Claude returns structured JSON with probability estimate (0-100), confidence level (LOW/MEDIUM/HIGH), reasoning, risks, and recommended side
- [x] **AI-03**: System calculates edge as AI probability minus market price, accounting for 0.1-0.2% taker fees
- [x] **AI-04**: System skips markets where Claude returns LOW confidence
- [x] **AI-05**: System enriches market context with recent news/web search results before sending to Claude for analysis

### Whale Tracking & Signals

- [x] **WHALE-01**: System tracks large trades ($10K+) via CLOB API trade endpoints
- [x] **WHALE-02**: System flags markets where multiple large traders buy in the same direction
- [x] **WHALE-03**: System computes composite signal score combining AI edge, confidence level, and whale alignment with configurable weights

### Rules Engine & Position Sizing

- [x] **RULES-01**: System applies configurable rules via a Python dataclass (min edge, min confidence, max position %, max open positions, min liquidity, min hours to expiry, price bounds, trade size bounds)
- [x] **RULES-02**: Rules engine returns PASS/FAIL with explanation for each rule that failed
- [x] **RULES-03**: System calculates position size using fractional Kelly Criterion (0.25x multiplier) capped at max trade size
- [x] **RULES-04**: System enforces bankroll protection (max % of balance per single trade)

### Paper Trading & Portfolio

- [x] **PAPER-01**: System executes paper trades automatically when a recommendation passes all rules
- [x] **PAPER-02**: System records each paper trade with entry price, size, shares, timestamp, and market ID
- [x] **PAPER-03**: System updates open positions with current market prices on each scan run
- [x] **PAPER-04**: System detects resolved markets and calculates realized P&L
- [x] **PAPER-05**: System manages virtual portfolio balance ($200 starting), tracking deposits, withdrawals, and running balance
- [x] **PAPER-06**: System models slippage (1-3 cent price impact) for realistic paper trading simulation
- [x] **PAPER-07**: System stores portfolio snapshots at each run for time-series performance tracking

### Calibration & Feedback

- [x] **CAL-01**: System logs every AI probability estimate alongside the market outcome after resolution
- [x] **CAL-02**: System computes calibration metrics (when AI said X%, actual outcome was Y%) across buckets
- [x] **CAL-03**: Dashboard displays calibration chart showing AI accuracy by probability bucket

### Notifications

- [x] **NOTIF-01**: System sends Telegram notification when a new recommendation is generated (market question, side, price, edge, size)
- [x] **NOTIF-02**: System sends daily Telegram digest with: open positions count, day P&L, total P&L, ROI %, win rate

### API Backend

- [x] **API-01**: FastAPI serves GET /api/markets (scanned markets with edge scores)
- [x] **API-02**: FastAPI serves GET /api/recommendations (active + history)
- [x] **API-03**: FastAPI serves GET /api/portfolio (current state + P&L)
- [x] **API-04**: FastAPI serves GET /api/portfolio/history (time-series for chart)
- [x] **API-05**: FastAPI serves GET /api/performance (win rate, avg edge, ROI, calibration data)
- [x] **API-06**: FastAPI serves POST /api/scan (trigger manual scan)

### Dashboard

- [x] **DASH-01**: Dashboard displays scanned markets table with edge scores, prices, volume, liquidity
- [x] **DASH-02**: Dashboard displays active recommendations with AI reasoning and composite scores
- [x] **DASH-03**: Dashboard displays paper portfolio with open positions, unrealized P&L, balance
- [x] **DASH-04**: Dashboard displays performance chart (cumulative ROI over time) via Recharts
- [x] **DASH-05**: Dashboard displays whale activity panel showing large trades and directional signals
- [x] **DASH-06**: Dashboard displays AI calibration chart (predicted vs actual probability)

### CLI & Automation

- [x] **CLI-01**: `scripts/scan_markets.py` performs one-off market scan and displays results
- [x] **CLI-02**: `scripts/run_daily.py` runs full pipeline: scan → filter → enrich → analyze → recommend → paper trade → update P&L → send notifications
- [x] **CLI-03**: `scripts/setup_telegram.py` configures Telegram bot token and chat ID

### Infrastructure

- [x] **INFRA-01**: Project uses .env for all secrets with .env.example template and .gitignore protection
- [x] **INFRA-02**: All Python functions have full type hints
- [x] **INFRA-03**: All significant operations logged via Python logging module
- [x] **INFRA-04**: All API calls wrapped in try/except with retry logic
- [x] **INFRA-05**: SQLite configured with WAL mode and busy_timeout for concurrent access
- [x] **INFRA-06**: All file paths use pathlib for Windows compatibility

## v2 Requirements

### Live Trading

- **LIVE-01**: System can execute real trades via py-clob-client with wallet integration
- **LIVE-02**: System requires minimum paper trading ROI threshold before enabling live mode

### Advanced Analytics

- **ADV-01**: Backtesting against historical market data
- **ADV-02**: Performance attribution by market category (politics, crypto, sports)
- **ADV-03**: Advanced calibration (Platt scaling)

## Out of Scope

| Feature | Reason |
|---------|--------|
| Multi-model AI ensemble (GPT + Claude + Gemini) | Tripled cost, routing complexity; one well-prompted model beats three mediocre ones |
| Real-time streaming / WebSocket tick data | Prediction market edges persist minutes to hours; batch scanning every 15-30 min is sufficient |
| Copy trading / auto-follow whales | Chasing entries after price already moved negates the edge |
| Live trading with real money | Must prove paper trading ROI first; 92.4% of Polymarket wallets are unprofitable |
| OAuth / multi-user support | Personal tool; no auth layer needed |
| Mobile app | Localhost dashboard is sufficient |
| OpenAI / alternative AI providers | Claude API only per project decision |
| Cross-platform arbitrage (Kalshi) | Legal review required; significant scope expansion |
| Social/sentiment analysis (Twitter/Reddit) | High noise, low signal; social sentiment already priced in faster than a script can process |

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| DATA-01 | Phase 1 | Complete |
| DATA-02 | Phase 1 | Complete |
| DATA-03 | Phase 1 | Complete |
| DATA-04 | Phase 1 | Complete |
| AI-01 | Phase 2 | Complete |
| AI-02 | Phase 2 | Complete |
| AI-03 | Phase 2 | Complete |
| AI-04 | Phase 2 | Complete |
| AI-05 | Phase 2 | Complete |
| WHALE-01 | Phase 2 | Complete |
| WHALE-02 | Phase 2 | Complete |
| WHALE-03 | Phase 2 | Complete |
| RULES-01 | Phase 2 | Complete |
| RULES-02 | Phase 2 | Complete |
| RULES-03 | Phase 2 | Complete |
| RULES-04 | Phase 2 | Complete |
| PAPER-01 | Phase 3 | Complete |
| PAPER-02 | Phase 3 | Complete |
| PAPER-03 | Phase 3 | Complete |
| PAPER-04 | Phase 3 | Complete |
| PAPER-05 | Phase 3 | Complete |
| PAPER-06 | Phase 3 | Complete |
| PAPER-07 | Phase 3 | Complete |
| CAL-01 | Phase 3 | Complete |
| CAL-02 | Phase 3 | Complete |
| CAL-03 | Phase 8 | Complete |
| NOTIF-01 | Phase 5 | Complete |
| NOTIF-02 | Phase 5 | Complete |
| API-01 | Phase 6 | Complete |
| API-02 | Phase 6 | Complete |
| API-03 | Phase 6 | Complete |
| API-04 | Phase 6 | Complete |
| API-05 | Phase 6 | Complete |
| API-06 | Phase 6 | Complete |
| DASH-01 | Phase 7 | Complete |
| DASH-02 | Phase 7 | Complete |
| DASH-03 | Phase 7 | Complete |
| DASH-04 | Phase 7 | Complete |
| DASH-05 | Phase 7 | Complete |
| DASH-06 | Phase 8 | Complete |
| CLI-01 | Phase 4 | Complete |
| CLI-02 | Phase 4 | Complete |
| CLI-03 | Phase 4 | Complete |
| INFRA-01 | Phase 1 | Complete |
| INFRA-02 | Phase 1 | Complete |
| INFRA-03 | Phase 1 | Complete |
| INFRA-04 | Phase 1 | Complete |
| INFRA-05 | Phase 1 | Complete |
| INFRA-06 | Phase 1 | Complete |

**Coverage:**
- v1 requirements: 49 total (note: count corrected from 45 — all categories recounted from requirement list)
- Satisfied: 47
- Pending (gap closure): 2 (CAL-03, DASH-06)
- Mapped to phases: 49
- Unmapped: 0

---
*Requirements defined: 2026-03-28*
*Last updated: 2026-03-28 after roadmap creation — all 49 v1 requirements mapped*
