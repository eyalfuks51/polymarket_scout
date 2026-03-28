# Feature Research

**Domain:** Polymarket Prediction Market Analysis & Paper Trading Tool
**Researched:** 2026-03-28
**Confidence:** HIGH (multiple official and community sources verified)

## Feature Landscape

### Table Stakes (Users Expect These)

Features users assume exist. Missing these = product feels incomplete.

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| Market list with live prices | Can't analyze what you can't see — foundation of everything | LOW | Gamma API is public, no auth; display YES/NO price, volume, liquidity |
| Market filtering by criteria | Too many markets (~10K+ active) to evaluate manually | LOW | Filter by min volume, min liquidity, days to expiry; standard in every scanner |
| Edge calculation (AI prob vs market price) | This is the core signal — without it there's no decision to make | MEDIUM | Delta = AI estimate minus market price; needs threshold (e.g., >5% edge) |
| AI probability estimation per market | Users of AI-backed tools expect AI judgment, not just data display | HIGH | Claude API call with structured context about the market; calibration matters |
| Paper trade execution | Tool claims to validate a strategy — must simulate trades | MEDIUM | Insert record with price, size, timestamp when edge threshold crossed |
| Portfolio P&L tracking | Paper trading is useless without knowing if it works | MEDIUM | Track open positions, realized/unrealized P&L, ROI, win rate |
| Telegram notifications for recommendations | Real-time alerts are table stakes in prediction market tooling; 90%+ of tools offer them | LOW | Use python-telegram-bot; new recommendation alerts are minimum |
| Resolved market settlement | Positions must close and P&L must update when markets resolve | MEDIUM | Poll for resolution via Gamma API; mark YES/NO outcome, update balance |
| Basic dashboard (markets + portfolio) | Visual summary of what's happening — CLI alone is not enough for ongoing use | MEDIUM | React + Recharts; markets table, portfolio summary, P&L chart |
| Daily performance digest | Users need periodic summary without checking dashboard constantly | LOW | Daily Telegram message: portfolio value, day P&L, win rate, top positions |

### Differentiators (Competitive Advantage)

Features that set the product apart. Not required, but valued.

| Feature | Value Proposition | Complexity | Notes |
|---------|-------------------|------------|-------|
| Whale activity tracking | Large traders signal conviction; combining whale + AI signal produces higher-confidence recommendations | MEDIUM | Track $10K+ trades via CLOB API; flag markets where whales agree with AI signal |
| Composite signal scoring | Single score synthesizing AI edge + confidence + whale alignment is more actionable than raw numbers | MEDIUM | Weighted sum: e.g., edge_pct*0.5 + confidence*0.3 + whale_signal*0.2; configurable weights |
| Configurable rules engine (dataclass params) | Non-technical user can tune strategy without touching code — min_edge, max_position_size, min_liquidity are all hot-configurable | LOW | Python dataclass with defaults; load from JSON or env vars; document every param |
| Kelly Criterion position sizing | Most paper traders use flat sizing; Kelly maximizes long-run growth and is standard in quant approaches | LOW | Use fractional Kelly (0.25x) to reduce drawdown; formula requires only estimated prob + market price |
| Market quality filtering before AI call | Most tools waste AI tokens on illiquid or about-to-expire markets; pre-filter reduces cost and noise | LOW | Gate on: volume_24h > $1K, liquidity > $500, days_to_expiry between 1 and 90 |
| Confidence-weighted AI output | Raw probability estimate without confidence is uninformative; flagging "LOW confidence" markets avoids false signals | MEDIUM | Ask Claude to return both prob_estimate and confidence level; skip LOW confidence positions |
| Performance attribution by market category | Knowing whether AI edge works on politics vs. crypto vs. sports markets guides strategy refinement | LOW | Tag each trade with market category from Gamma API; aggregate P&L by tag |
| Win rate and ROI trend chart | Running performance curve distinguishes luck from skill; lets user decide when to go live | LOW | Recharts LineChart over time; cumulative ROI is most useful single metric |

### Anti-Features (Commonly Requested, Often Problematic)

Features that seem good but create problems.

| Feature | Why Requested | Why Problematic | Alternative |
|---------|---------------|-----------------|-------------|
| Multi-model AI ensemble (GPT + Claude + Gemini) | Open-source bots popularized this; seems like more coverage | Tripled API cost, routing complexity, inconsistent prompts, impossible to attribute which model caused bad calls; 3 mediocre prompts don't beat 1 great prompt | Single model (Claude) with excellent system prompt and structured output; validate calibration over time |
| Real-time streaming / live tick data | Feels more professional; predicts momentum | CLOB WebSocket is complex, Polymarket rate-limits aggressive polling; prediction markets don't reward tick-level speed for AI analysis (edges persist minutes to hours) | Batch scan every 15-30 minutes; sufficient for AI-driven strategy, not latency arbitrage |
| Copy trading (auto-follow top wallets) | Popular feature in ecosystem (PolyGun, PolymarketScan Picks) | Chasing entries after whale already moved price negates the edge; requires on-chain execution infra | Track whale activity as a signal to feed into your own AI analysis, not as a copy trigger |
| Live trading with real money (Phase 1) | End goal of the whole project | Zero paper trading validation yet; 92.4% of Polymarket wallets are unprofitable; fees now 0.1-0.2% per side; strategy needs proof before real capital | Paper trade for minimum 2-4 weeks and require >ROI threshold before enabling |
| Backtesting on historical data | Quant standard; feels rigorous | Polymarket historical data is sparse and messy; backtesting predictions markets is gambler's fallacy — past market efficiency doesn't predict future edge windows | Forward test via paper trading; it's harder to fool yourself and reflects current market conditions |
| Arbitrage detection across Kalshi/Polymarket | High-value when it works | Arb opportunities vanish in seconds; requires ultra-low latency execution, exchange accounts on both platforms, legal review (Kalshi is US-regulated); far out of scope | Flag large price divergences as informational signal only, not a trade trigger |
| Social/sentiment analysis (Twitter/Reddit) | Sounds like edge; many tools advertise it | NLP on social text adds latency, cost, and noise; social sentiment is already priced into Polymarket faster than a Python script can process it | Rely on Claude's trained knowledge of events plus structured market context; cleaner signal |
| User accounts, OAuth, multi-user support | Feels like a "real product" | This is a personal tool; adding auth adds weeks of work with zero benefit for a single user | Environment variable API keys; no auth layer needed |

## Feature Dependencies

```
Market Scanner (Gamma API polling)
    └──requires──> Market Quality Filter (volume, liquidity, expiry)
                       └──requires──> AI Analysis (Claude prob estimation)
                                          └──requires──> Edge Calculation (AI prob vs market price)
                                                             └──requires──> Rules Engine (min edge, etc.)
                                                                                └──requires──> Paper Trade Execution
                                                                                                   └──requires──> Portfolio P&L Tracker
                                                                                                                      └──requires──> Resolved Market Settlement

Whale Tracker (CLOB API)
    └──enhances──> Composite Signal Score
                       └──enhances──> Rules Engine (composite score threshold)

Portfolio P&L Tracker
    └──enables──> Performance Chart (Recharts)
    └──enables──> Daily Telegram Digest
    └──enables──> Performance Attribution by Category

Telegram Bot setup
    └──enables──> New Recommendation Alerts
    └──enables──> Daily Performance Digest

AI Analysis
    └──requires──> Confidence Output (to gate LOW confidence markets)
```

### Dependency Notes

- **Market Quality Filter requires Scanner:** You cannot filter without first fetching market data from Gamma API.
- **AI Analysis requires Market Quality Filter:** Sending all 10K+ markets to Claude is cost-prohibitive; filter first to ~20-50 candidates per run.
- **Paper Trade Execution requires Rules Engine:** Raw edge scores should not auto-trade — the rules engine applies minimum thresholds, position limits, and Kelly sizing before committing.
- **Portfolio P&L requires Resolved Market Settlement:** Open positions have unrealized P&L; settled positions determine win rate. Settlement must be polled or triggered.
- **Whale Tracker enhances Composite Score:** Whale signal is optional — if CLOB call fails, the system should degrade gracefully and use AI + edge only.
- **Daily Digest requires Portfolio Tracker:** Cannot summarize what is not tracked.
- **Performance Chart requires time-series P&L records:** Snapshots must be stored in SQLite at each scan run for trend visualization to work.

## MVP Definition

### Launch With (v1)

Minimum viable product — what's needed to validate the concept.

- [ ] Market scanner with quality filters (volume, liquidity, days-to-expiry) — without this nothing else runs
- [ ] AI probability estimation via Claude with confidence output — core value prop
- [ ] Edge calculation and composite scoring — translates AI output into a signal
- [ ] Rules engine with configurable dataclass params — prevents bad trades
- [ ] Paper trade execution with Kelly sizing — records decisions for validation
- [ ] Portfolio P&L tracker with position management — tells you if strategy works
- [ ] Resolved market settlement and P&L finalization — closes the feedback loop
- [ ] Telegram new-recommendation alerts — real-time awareness without dashboard polling
- [ ] CLI script for one-off scan and daily automated run — enables scheduling
- [ ] Basic FastAPI backend exposing portfolio and market data — feeds dashboard

### Add After Validation (v1.x)

Features to add once core paper trading loop is proven working.

- [ ] Whale activity tracker via CLOB API — add as signal once base signal is calibrated
- [ ] React dashboard (markets table, portfolio summary, P&L chart) — add when there's data worth visualizing (after 1-2 weeks paper trading)
- [ ] Daily Telegram digest with performance summary — add once portfolio has meaningful history
- [ ] Performance attribution by market category — add once win rate data is meaningful (50+ resolved trades)
- [ ] Whale activity dashboard panel — add alongside whale tracker integration

### Future Consideration (v2+)

Features to defer until product-market fit is established.

- [ ] Live trading with real money — requires proven paper trading ROI over 2-4 weeks minimum; out of scope for Phase 1
- [ ] Historical backtesting — defer until forward testing proves the strategy; may never be needed
- [ ] Cross-platform arbitrage detection (Kalshi) — requires legal review of Kalshi US regulations; significant scope expansion
- [ ] Advanced calibration (Platt scaling, ensemble spread penalty) — premature optimization; calibrate manually first
- [ ] Mobile app or PWA — localhost dashboard is sufficient; mobile is wasted effort for personal tool

## Feature Prioritization Matrix

| Feature | User Value | Implementation Cost | Priority |
|---------|------------|---------------------|----------|
| Market scanner + quality filter | HIGH | LOW | P1 |
| AI probability estimation (Claude) | HIGH | MEDIUM | P1 |
| Edge calculation | HIGH | LOW | P1 |
| Rules engine (dataclass config) | HIGH | LOW | P1 |
| Paper trade execution | HIGH | MEDIUM | P1 |
| Portfolio P&L tracker | HIGH | MEDIUM | P1 |
| Resolved market settlement | HIGH | MEDIUM | P1 |
| Telegram new-recommendation alert | HIGH | LOW | P1 |
| CLI scripts (one-off + daily) | HIGH | LOW | P1 |
| FastAPI backend | HIGH | LOW | P1 |
| Kelly criterion position sizing | MEDIUM | LOW | P1 |
| Confidence-gated AI output | MEDIUM | LOW | P1 |
| Whale activity tracker | MEDIUM | MEDIUM | P2 |
| Composite signal score | MEDIUM | LOW | P2 |
| React dashboard | MEDIUM | MEDIUM | P2 |
| Daily Telegram digest | MEDIUM | LOW | P2 |
| Performance attribution by category | MEDIUM | LOW | P2 |
| P&L trend chart (Recharts) | MEDIUM | LOW | P2 |
| Historical backtesting | LOW | HIGH | P3 |
| Live trading | LOW (scope) | HIGH | P3 |
| Multi-model AI ensemble | LOW | HIGH | P3 (avoid) |
| Real-time streaming | LOW | HIGH | P3 (avoid) |
| Copy trading | LOW | HIGH | P3 (avoid) |

**Priority key:**
- P1: Must have for launch
- P2: Should have, add when possible
- P3: Nice to have, future consideration

## Competitor Feature Analysis

| Feature | PolySimulator | Polywhaler / Prediedge | dylanpersonguy AI Bot | Our Approach |
|---------|---------------|------------------------|----------------------|--------------|
| Paper trading | Yes — $1K virtual balance, no wallet required | No | Yes — default mode before live | Yes — $200 starting balance, SQLite persistence |
| Market scanning | Browse markets manually | Alerts on specific markets | Automated Gamma API scan | Automated scan with quality pre-filter |
| AI probability estimation | No — uses live market prices only | No | Yes — GPT/Claude/Gemini ensemble | Yes — Claude single model with structured prompt |
| Edge detection | No | No | Yes — model prob vs market price | Yes — explicit edge_pct threshold |
| Whale tracking | No | Yes — core product | Yes — conviction scoring | Yes — CLOB API signal, feeds composite score |
| Notifications | No | Telegram alerts (paid for real-time) | Telegram/Discord/Slack | Telegram (free, always real-time) |
| Dashboard | No | Web analytics platform | 9-tab glassmorphism dark UI | Simple React: markets, portfolio, chart |
| Position sizing | Flat (manual) | N/A | Fractional Kelly with 7 multipliers | Fractional Kelly (0.25x), simple formula |
| Rules engine | No | No | 15+ risk checks | Configurable dataclass, ~5-8 key params |
| Daily digest | No | No | Yes | Yes — P&L, win rate, ROI |
| Open source | No | No | Yes (TypeScript) | Yes (Python) |

## Sources

- [PolySimulator — Free Polymarket & Kalshi Paper Trading Simulator](https://polysimulator.com)
- [PolymarketScan — Traders, Markets & Data Explorer](https://polymarketscan.org/)
- [The Definitive Guide to the Polymarket Ecosystem: 170+ Tools](https://defiprime.com/definitive-guide-to-the-polymarket-ecosystem)
- [Polywhaler — Polymarket Insider & Whale Tracker](https://www.polywhaler.com/)
- [Prediedge — Real-time analytics and whale tracking](https://polymark.et/product/prediedge)
- [Fully-Autonomous-Polymarket-AI-Trading-Bot (GitHub)](https://github.com/dylanpersonguy/Fully-Autonomous-Polymarket-AI-Trading-Bot)
- [Polymarket Agents official framework (GitHub)](https://github.com/Polymarket/agents)
- [Best Polymarket Analysis Tools 2026 (Medium)](https://prediction-market.medium.com/best-polymarket-analysis-tools-2026-the-6-800-mistake-that-led-me-to-the-only-stack-that-actually-68d082aafa7a)
- [Polymarket Scanner — Live Market Scanner with Whale Intelligence](https://polymarket-scanner.xyz/)
- [Kelly Criterion for Polymarket — Polymarket Bot docs](https://www.mintlify.com/joicodev/polymarket-bot/risk/kelly-criterion)
- [The Math of Prediction Markets: Binary Options, Kelly Criterion, and CLOB Pricing](https://navnoorbawa.substack.com/p/the-math-of-prediction-markets-binary)
- [Top 10 Polymarket Alert Bots (March 2026)](https://signals.coincodecap.com/polymarket-alert-bots)
- [This Trader Lost $2 Million on Polymarket: 5 Mistakes to Avoid](https://beincrypto.com/polymarket-trader-loss-risk-management/)
- [Nevua Markets — Polymarket Watchlists and Alerts](https://nevua.markets/)
- [Polymarket Strategies: 2026 Guide for Profitable Trading](https://cryptonews.com/cryptocurrency/polymarket-strategies/)

---
*Feature research for: Polymarket Smart Scout — prediction market analysis and paper trading*
*Researched: 2026-03-28*
