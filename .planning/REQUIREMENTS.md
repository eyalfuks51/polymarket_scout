# Requirements: Polymarket Scout v2.0

**Defined:** 2026-03-31
**Core Value:** Generate alpha on Polymarket via calibrated fair value estimates from adversarial debate, with strict structural filters and disciplined sizing.

## v2.0 Requirements

Requirements for v2.0 release. Each maps to roadmap phases.

### Market Data

- [x] **DATA-01**: User can fetch structured market data (price, volume, liquidity, resolution date, category) for any Polymarket market by URL or condition ID
- [x] **DATA-02**: User can run structural filters on a market (10-90% prob, >$50K liquidity, 7-90d resolution, politics/geopolitics category)
- [x] **DATA-03**: User receives clear rejection reasons when a market fails structural filters
- [x] **DATA-04**: User can flag markets with ambiguous resolution criteria (warning, not hard reject)

### Calibration

- [x] **CAL-01**: User can collect historical resolution data for resolved politics/geopolitics markets from Polymarket
- [x] **CAL-02**: User can view a calibration table showing actual resolution rates by price bucket (10pp buckets)
- [x] **CAL-03**: User can compute fair value as empirical base rate ± bounded LLM adjustment (clamped ±10pp)
- [x] **CAL-04**: User can see edge calculation (fair value − market price) with minimum edge threshold (3pp)
- [x] **CAL-05**: User receives confidence notes (e.g., "Base rate from 47 historical markets" vs "No historical data")

### Context Aggregation

- [x] **CTX-01**: User receives structured context report (news summary, comparable events, resolution nuances, structural factors) via Claude Sonnet with web search
- [x] **CTX-02**: User receives a bounded LLM adjustment (−10 to +10pp) with explicit reasoning — system prompt enforces "context aggregator, NOT probability oracle"

### Adversarial Debate

- [x] **DBT-01**: User receives a bear case (failure argument, key risk factors) from Opus-powered skeptical agent with web search
- [x] **DBT-02**: User receives a bull case (success argument, key success factors) from Opus-powered optimistic agent with web search
- [x] **DBT-03**: User receives a calibrated probability from neutral calibrator that synthesizes bear + bull cases within ±10pp of Phase 1 fair value
- [x] **DBT-04**: User receives confidence rating (HIGH/MEDIUM/LOW) and recommendation (BUY_YES/BUY_NO/SKIP) with LOW confidence always → SKIP

### Pipeline

- [x] **PIPE-01**: User can run `scout analyze <market>` for full pipeline: fetch → filter → base rate → context → fair value → debate → report
- [x] **PIPE-02**: User can run `scout scan` to screen all politics/geopolitics markets, filter, analyze top candidates
- [x] **PIPE-03**: User can run `scout scan --phase1-only` for cheap screening (Sonnet only, skip Opus debate)
- [x] **PIPE-04**: User receives Telegram alerts for BUY_YES/BUY_NO signals with market price, calibrated prob, edge, confidence, and one-line bear/bull summary

### Paper Trading

- [x] **TRADE-01**: All BUY signals are automatically logged to SQLite (market ID, prices, fair values, confidence, recommendation, edge)
- [x] **TRADE-02**: User can view P&L summary of resolved paper trades via `paper_trader results`
- [x] **TRADE-03**: User can view open paper trades with current vs entry price via `paper_trader pending`
- [x] **TRADE-04**: User can resolve paper trades against Polymarket outcomes via `paper_trader resolve`

## Future Requirements

Deferred to future milestone. Tracked but not in current roadmap.

### Live Trading
- **LIVE-01**: User can execute real trades on Polymarket when paper trading proves positive ROI over 30+ trades
- **LIVE-02**: User can set bankroll limits and risk parameters for live trading

### Advanced Calibration
- **ACAL-01**: User can see systematic bias detection (e.g., consistently overconfident on incumbent markets)
- **ACAL-02**: Calibration metrics fed back into synthesizer prompt automatically

## Out of Scope

Explicitly excluded. Documented to prevent scope creep.

| Feature | Reason |
|---------|--------|
| Sports/crypto/entertainment markets | Different dynamics, less LLM advantage, no fee-free trading |
| OpenAI or local models | Claude API only — consistency, quality, web search capability |
| PostgreSQL | SQLite sufficient for single-user paper trading |
| Live trading with real money | Must prove ROI on paper first (30+ trades) |
| Mobile app | CLI + web dashboard sufficient |
| Multi-user support | Single user system |

## Traceability

Which phases cover which requirements. Updated during roadmap creation.

| Requirement | Phase | Status |
|-------------|-------|--------|
| DATA-01 | Phase 14 | Complete |
| DATA-02 | Phase 14 | Complete |
| DATA-03 | Phase 14 | Complete |
| DATA-04 | Phase 14 | Complete |
| CAL-01 | Phase 21 | Complete |
| CAL-02 | Phase 21 | Complete |
| CAL-03 | Phase 16 | Complete |
| CAL-04 | Phase 16 | Complete |
| CAL-05 | Phase 16 | Complete |
| CTX-01 | Phase 17 | Complete |
| CTX-02 | Phase 17 | Complete |
| DBT-01 | Phase 18 | Complete |
| DBT-02 | Phase 18 | Complete |
| DBT-03 | Phase 18 | Complete |
| DBT-04 | Phase 18 | Complete |
| PIPE-01 | Phase 19 | Complete |
| PIPE-02 | Phase 19 | Complete |
| PIPE-03 | Phase 19 | Complete |
| PIPE-04 | Phase 19 | Complete |
| TRADE-01 | Phase 21 | Complete |
| TRADE-02 | Phase 20 | Complete |
| TRADE-03 | Phase 20 | Complete |
| TRADE-04 | Phase 20 | Complete |

**Coverage:**
- v2.0 requirements: 23 total
- Mapped to phases: 23
- Complete: 20
- Pending (gap closure): 3 (CAL-01, CAL-02, TRADE-01)
- Unmapped: 0 ✓

---
*Requirements defined: 2026-03-31*
*Last updated: 2026-03-31 — traceability filled after roadmap creation*
