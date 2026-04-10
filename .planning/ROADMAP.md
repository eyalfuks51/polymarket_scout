# Roadmap: Polymarket Scout v3.1

## Milestones

- ✅ **v1.0 MVP** — Phases 1-9 (shipped 2026-03-30)
- ✅ **v1.1 Self-Improving Intelligence & Production Hardening** — Phases 10-13 (shipped 2026-03-30)
- ✅ **v2.0 Calibrated Fair Value Engine + Multi-Agent Adversarial Debate** — Phases 14-21 (shipped 2026-04-01)
- ✅ **v2.1 Domain Specialization Engine** — Phases 22-27 (shipped 2026-04-07)
- ✅ **v3.0 Observability & Operational Maturity** — Phases 28-29 (shipped 2026-04-08)
- ✅ **v3.1 News Velocity Engine** — Phases 30-33 (shipped 2026-04-08)
- 🚧 **v3.2 Lagging Indicators & Performance Attribution** — Phases 37-39 (in progress)

## Architecture Decisions

- Focus exclusively on politics/geopolitics markets (fee-free, less efficient)
- Never use single naive "what's the probability?" prompt — LLMs have acquiescence bias
- Multi-agent adversarial prompting: Bear → Bull → Calibrator
- Fair value = empirical base rate ± bounded LLM adjustment (max ±10pp)
- Position sizing: Quarter-Kelly (0.25x), max 5% bankroll per trade
- Structural filters: 10-90% prob, >$10K liquidity, 7-365d resolution, 3pp min edge
- Claude Sonnet for scanning/context, Claude Opus for deep analysis/debate agents

---

## Phases

<details>
<summary>✅ v1.0 MVP (Phases 1-9) - SHIPPED 2026-03-30</summary>

Phases 1-9 delivered ~9,600 LOC: Gamma API scanner, two-tier Claude analysis, paper trading engine, whale tracker, Kelly sizing, CLI, Telegram notifications, React dashboard.

</details>

<details>
<summary>✅ v1.1 Self-Improving Intelligence & Production Hardening (Phases 10-13) - SHIPPED 2026-03-30</summary>

Phases 10-13 delivered: trade guard clauses, prompt de-anchoring, parallel Tier 1 analysis (3x speed), whale tracker restoration, position re-evaluation agent, Telegram alerts for material probability shifts.

</details>

<details>
<summary>✅ v2.0 Calibrated Fair Value Engine + Multi-Agent Adversarial Debate (Phases 14-21) - SHIPPED 2026-04-01</summary>

**Milestone Goal:** Replace naive single-prompt probability estimates with calibrated fair values derived from empirical base rates and multi-agent adversarial debate, gated by structural filters.

- [x] **Phase 14: Market Data + Structural Filters** - Fetch structured market data and gate markets through structural pre-analysis filters (completed 2026-03-31)
- [x] **Phase 15: Historical Base Rates** - Collect resolved market history and build empirical calibration table (completed 2026-03-31)
- [x] **Phase 16: Fair Value Engine** - Combine base rates + bounded LLM context adjustment into calibrated fair value (completed 2026-03-31)
- [x] **Phase 17: Context Aggregation** - LLM context report (news, analogies, resolution nuances) with bounded adjustment (completed 2026-03-31)
- [x] **Phase 18: Adversarial Debate** - Bear/Bull/Calibrator agents producing confidence-rated recommendation (completed 2026-03-31)
- [x] **Phase 19: Pipeline Integration** - End-to-end CLI commands with Telegram alerts (completed 2026-03-31)
- [x] **Phase 20: Paper Trading Logger** - Auto-log BUY signals and track P&L through resolution (completed 2026-03-31)
- [x] **Phase 21: Bridge Wiring Fixes** - Register base-rates CLI + wire analyze-path paper trade logging (gap closure) (completed 2026-04-01)

</details>

<details>
<summary>✅ v2.1 Domain Specialization Engine (Phases 22-27) — SHIPPED 2026-04-07</summary>

Phases 22-27 delivered: DomainProfile registry (106 politics slugs), politics expert profile with stage-specific base rates and bear/bull/calibrator guidance, auto-injection into analyze_market pipeline, per-category base rate calibration with 20-sample fallback, fail-closed spread filter, `scout domain show` CLI, per-domain scan breakdown.

- [x] **Phase 22: Domain Registry** — DomainProfile @dataclass + get_domain_profile(slug) registry (completed 2026-04-06)
- [x] **Phase 23: Domain Profiles** — Politics profile with expert guidance + default fallback (completed 2026-04-06)
- [x] **Phase 24: Pipeline Wiring** — domain_profile injected into context_engine + debate agents (completed 2026-04-06)
- [x] **Phase 25: Category Calibration** — per-category base rates with fallback + --category CLI flag (completed 2026-04-06)
- [x] **Phase 26: Trade Quality Guards** — fail-closed spread filter (spread=None rejects) (completed 2026-04-07)
- [x] **Phase 27: Domain-Aware Prompts** — expert guidance strings enriched + scout domain show CLI (completed 2026-04-07)

</details>

<details>
<summary>✅ v3.0 Observability & Operational Maturity (Phases 28-29) — SHIPPED 2026-04-08</summary>

Phases 28-29 delivered ~3,090 LOC: React paper trade dashboard (KPI cards, domain table, calibration scatter), FastAPI stats endpoints, live MTM engine with auto-settlement, daily portfolio snapshots, Telegram digest, and `scout paper-digest` CLI.

- [x] **Phase 28: Paper Trade Dashboard** — Paper trade performance panel in React dashboard with KPI cards, domain breakdown, and calibration scatter plot (completed 2026-04-07)
- [x] **Phase 29: v2.0 Portfolio Management** — Mark-to-market engine, settlement, daily snapshots, Telegram digest, and console digest CLI (completed 2026-04-07)

</details>

### 🚧 v3.1 News Velocity Engine (In Progress)

**Milestone Goal:** React to breaking news in real-time by monitoring open paper trades for material probability-shifting events, taking informed actions (HOLD/ADD/EXIT), and surfacing everything in the dashboard.

- [x] **Phase 30: News Check Engine** — Core news detection: Claude web search per open trade, Sonnet materiality assessment (>5pp threshold), `scout news-check` CLI (completed 2026-04-08)
- [x] **Phase 31: News Action Engine** — Re-evaluation on news: Bear/Bull mini-debate, HOLD/ADD/EXIT thresholds, ADD/EXIT execution, Telegram alerts, early-exit P&L tracking (completed 2026-04-08)
- [x] **Phase 32: News Velocity Scheduler** — APScheduler 15-min daemon (08:00-22:00), hourly cost cap enforcement, auto news-check + reeval pipeline (completed 2026-04-08)
- [ ] **Phase 33: News & Live P&L Dashboard** — DB schema for news events, FastAPI extensions, live current_price/unrealized_pnl in API response, React dashboard integration

---

## Phase Details

### Phase 14: Market Data + Structural Filters
**Goal**: Users can fetch any Polymarket market's structured data and know immediately whether it passes structural filters
**Depends on**: Phase 13 (v1.1 complete)
**Requirements**: DATA-01, DATA-02, DATA-03, DATA-04
**Success Criteria** (what must be TRUE):
  1. User can run `scout analyze <url>` and see structured market data (price, volume, liquidity, resolution date, category)
  2. User can see a clear PASS or FAIL with specific rejection reasons when a market fails any structural filter (prob band, liquidity, time horizon, category)
  3. User can see an ambiguity warning when a market's resolution criteria are absent or suspiciously short, without the market being hard-rejected
  4. A market at 65% YES, $120K liquidity, resolving in 45 days in the politics category passes all filters
  5. A market at 5% YES or $10K liquidity or resolving in 3 days is rejected with the specific failing reason
**Plans**: 1 plan

Plans:
- [x] 14-01-PLAN.md — MarketData fetcher + structural filters with rejection reasons and ambiguity warnings

**Implementation notes:**
- Build `scout/market_data.py` — accepts URL or condition_id, returns typed `MarketData` dataclass
- Build `scout/filters.py` — returns `FilterResult(passed, rejection_reasons)` with DATA-04 ambiguity warning
- Use Polymarket CLOB API + Gamma API; search for current endpoint structure before building
- Category matching may need fuzzy matching or a whitelist (check actual Polymarket category strings)
- CLI test: `py -m scout.market_data <url>` and `py -m scout.filters <condition_id>`

### Phase 15: Historical Base Rates
**Goal**: Users can view an empirical calibration table showing how often politics/geopolitics markets at each price bucket actually resolved YES
**Depends on**: Phase 14
**Requirements**: CAL-01, CAL-02
**Success Criteria** (what must be TRUE):
  1. User can run `scout base-rates --collect` and have resolved politics/geopolitics markets fetched and stored in local SQLite without re-fetching on repeat runs
  2. User can run `scout base-rates --show` and see a calibration table with 10pp buckets (10-20%, 20-30%, ..., 80-90%) showing historical resolution rates and sample counts per bucket
  3. The calibration table shows at least one bucket with N > 5 resolved markets (data actually populated, not empty)
**Plans**: 1 plan

Plans:
- [x] 15-01-PLAN.md — Resolved market collector + calibration table with CLI commands

**Implementation notes:**
- Build `scout/base_rates.py` — queries Polymarket Gamma API for RESOLVED markets in politics/geopolitics
- Store in `data/calibration.db` SQLite with fields: final_resolution, last_price, category, resolution_date
- Calibration function: given price bucket → historical YES resolution rate + sample count
- No LLM calls in this module — pure empirical data
- If Polymarket API doesn't expose resolved markets directly, use web search to find the right endpoint

### Phase 16: Fair Value Engine
**Goal**: Users can see a calibrated fair value for any market that passes structural filters, combining empirical base rates with a bounded LLM context adjustment
**Depends on**: Phase 15 (base rates), Phase 17 (context aggregation — can be built in parallel, integrated here)
**Requirements**: CAL-03, CAL-04, CAL-05
**Success Criteria** (what must be TRUE):
  1. User sees a fair value derived as `base_rate + clamped_llm_adjustment` (adjustment always within ±10pp)
  2. User sees edge = fair_value − market_price and whether it clears the 3pp minimum threshold
  3. User sees a confidence note stating the sample size backing the base rate (e.g., "Base rate from 47 historical markets in 60-70% bucket") or a warning when no historical data exists
  4. When no historical data exists for a bucket, system falls back to market price as base rate and shows a warning — not a crash
**Plans**: 1 plan

Plans:
- [x] 16-01-PLAN.md — FairValueResult dataclass + compute_fair_value with TDD (base rate lookup, LLM adjustment clamping, edge calculation, confidence notes)

**Implementation notes:**
- Build `scout/fair_value.py` — accepts market_price, optional llm_adjustment, returns `FairValueResult`
- Logic: look up bucket → apply clamped LLM adjustment → compute edge → check 3pp threshold
- Clamp final fair_value to [0.05, 0.95]
- `FairValueResult` fields: fair_value, base_rate, llm_adjustment, edge, edge_sufficient, confidence_note
- CLI test: `py -m scout.fair_value <condition_id>` runs full chain up to this point

### Phase 17: Context Aggregation
**Goal**: Users receive a structured context report (news, comparable events, resolution nuances, structural factors) from Claude Sonnet with a bounded ±10pp adjustment — as a context aggregator, not a probability oracle
**Depends on**: Phase 14
**Requirements**: CTX-01, CTX-02
**Success Criteria** (what must be TRUE):
  1. User sees a context report with recent news summary (3-5 bullets), comparable historical events, resolution nuances, and structural factors for any analyzed market
  2. User sees a bounded LLM adjustment (−10 to +10pp) with explicit written reasoning for the direction and magnitude
  3. The system prompt enforces "context aggregator, NOT probability oracle" — the model does not output a raw probability; it outputs adjustment + context
  4. User can run `py -m src.context_engine <condition_id>` and get the full context report independently
**Plans**: 1 plan

Plans:
- [x] 17-01-PLAN.md — ContextReport dataclass + generate_context_report with Anthropic SDK + CLI

**Implementation notes:**
- Build `src/context_engine.py` using `claude-sonnet-4-20250514` via Anthropic SDK
- Enable web search tool so Claude can retrieve current news
- System prompt: "You are a context aggregator, NOT a probability oracle. Do NOT output a probability estimate."
- Output `ContextReport` dataclass: news_summary, comparable_events, resolution_nuances, structural_factors, llm_adjustment (float, clamped)
- User prompt must include: market question, current price, resolution criteria, resolution date

### Phase 18: Adversarial Debate
**Goal**: Users receive a three-agent adversarial debate (Bear/Bull/Calibrator) producing a confidence-rated recommendation that synthesizes both sides within ±10pp of the Phase 16 fair value
**Depends on**: Phase 16, Phase 17
**Requirements**: DBT-01, DBT-02, DBT-03, DBT-04
**Success Criteria** (what must be TRUE):
  1. User sees a bear case argument (200-400 words) with 3-5 specific risk factors from a skeptical Opus agent that has run web search
  2. User sees a bull case argument (200-400 words) with 3-5 success factors from an optimistic Opus agent that has run web search
  3. User sees a calibrated probability from the neutral Calibrator agent that is within ±10pp of the Phase 16 fair value, or includes extraordinary evidence justification if it deviates
  4. User sees a recommendation of BUY_YES / BUY_NO / SKIP with a confidence rating (HIGH/MEDIUM/LOW), and LOW confidence always yields SKIP
**Plans**: 2 plans

Plans:
- [x] 18-01-PLAN.md — BearCase/BullCase dataclasses + Bear and Bull agent functions with TDD
- [x] 18-02-PLAN.md — DebateResult + Calibrator agent + compute_recommendation + run_debate orchestrator + CLI

**Implementation notes:**
- Single module `scout/debate.py` — BearCase/BullCase/DebateResult dataclasses, internal agent functions, public `run_debate()` orchestrator, `compute_recommendation()`, CLI entry point
- `claude-opus-4-20250514` for all three agents; Bear/Bull have web search, Calibrator does NOT
- Bear/Bull run in parallel via `asyncio.gather()`; Calibrator runs after both complete
- Recommendation computed deterministically in Python (not by LLM): confidence-tiered sizing
- CLI test: `py -m scout.debate <condition_id>` runs full chain through all three agents
- Cost note: 3 Opus calls per market — Phase 19 `--phase1-only` flag limits Opus spend on scans

### Phase 19: Pipeline Integration
**Goal**: Users can run `scout analyze` and `scout scan` for end-to-end analysis with Telegram alerts for BUY signals
**Depends on**: Phase 18
**Requirements**: PIPE-01, PIPE-02, PIPE-03, PIPE-04
**Success Criteria** (what must be TRUE):
  1. User can run `scout analyze <market>` and receive a full report: market data → filters → base rate → context → fair value → debate → recommendation
  2. User can run `scout scan` to screen all politics/geopolitics markets, apply structural filters, run Phase 1 fair value on passing markets, then run adversarial debate on top candidates by edge
  3. User can run `scout scan --phase1-only` to do cheap screening (Sonnet only, no Opus debate calls) for markets worth watching
  4. User receives a Telegram message for BUY_YES/BUY_NO signals containing: market question, market price, calibrated probability, edge, confidence, one-line bear summary, one-line bull summary
**Plans**: 2 plans

Plans:
- [x] 19-01-PLAN.md — Pipeline orchestration (analyze_market + scan_markets) and CLI commands
- [x] 19-02-PLAN.md — Telegram alerts for BUY signals with --dry-run support

**Implementation notes:**
- Update `src/scout.py` to wire all phases together
- `scout scan` flow: fetch markets → filters → Phase 1 fair value → if edge > 3pp, run Phase 2 debate → Telegram for BUY signals
- `scout scan --phase1-only` runs only Sonnet (no Opus), prints ranked edge table
- Telegram: existing `@BracketRun_bot`, admin chat ID `343038919`
- `--dry-run` flag skips Telegram sends for testing
- Phase 20 paper trader wires in here automatically on any BUY signal

### Phase 20: Paper Trading Logger
**Goal**: Users can track all BUY signals as paper trades from entry through resolution with P&L tracking
**Depends on**: Phase 19
**Requirements**: TRADE-01, TRADE-02, TRADE-03, TRADE-04
**Success Criteria** (what must be TRUE):
  1. Every BUY_YES or BUY_NO recommendation from a scan is automatically logged to SQLite with market ID, prices, fair values, confidence, recommendation, edge, and resolution date — no manual step required
  2. User can run `paper_trader results` and see a P&L summary of all resolved paper trades with hypothetical profit/loss using quarter-Kelly sizing
  3. User can run `paper_trader pending` and see all open paper trades with current market price vs entry price
  4. User can run `paper_trader resolve` and have the system check Polymarket for resolved markets, update outcomes, and compute final P&L automatically
**Plans**: 2 plans

Plans:
- [x] 20-01-PLAN.md — PaperTradeLogRow model + auto-logging from pipeline + results/pending CLI commands
- [x] 20-02-PLAN.md — resolve_trades function for automatic resolution checking + paper-resolve CLI

**Implementation notes:**
- Build `scout/paper_trader.py` with SQLite table: market_id, market_question, timestamp, market_price_at_signal, fair_value_phase1, calibrated_probability_phase2, confidence, recommendation, edge, resolution_date, actual_resolution, pnl_if_traded
- Wire into `scout.py` scan flow so BUY signals auto-log without user action
- P&L calculation: edge x hypothetical stake using quarter-Kelly sizing
- `paper_trader resolve` queries Polymarket for resolution status of open trades

### Phase 21: Bridge Wiring Fixes
**Goal**: Close audit gaps by wiring base-rates CLI into unified entrypoint and adding paper trade logging to the analyze path
**Depends on**: Phase 20
**Requirements**: CAL-01, CAL-02, TRADE-01
**Gap Closure:** Closes gaps from v2.0 milestone audit
**Success Criteria** (what must be TRUE):
  1. User can run `scout base-rates collect` and `scout base-rates show` from the unified CLI (not just `py -m scout.base_rates`)
  2. Running `scout analyze <url>` on a market that produces a BUY signal automatically logs the signal to `paper_trade_logs` table
  3. All existing tests continue to pass
**Plans**: 1 plan

Plans:
- [x] 21-01-PLAN.md — Register base_rates_cli in bridge.py + wire log_buy_signal in _analyze_async + tests

**Implementation notes:**
- Register `base_rates_cli` Click group in `bridge.py` unified CLI (one `cli.add_command()` call)
- Add `log_buy_signal()` call in `_analyze_async` when recommendation is BUY_YES or BUY_NO
- Add integration tests verifying both wiring paths
- Minimal change — all underlying functionality already works

### Phase 30: News Check Engine
**Goal**: User can run `scout news-check` and see materiality assessments for all open paper trades
**Depends on**: Phase 29 (paper trading infrastructure)
**Requirements**: NEWS-01, NEWS-02, NEWS-03
**Success Criteria** (what must be TRUE):
  1. User can run `scout news-check` and see a per-trade summary: market question, news found, materiality verdict (material / not material), and estimated probability direction + magnitude for flagged events
  2. Claude Sonnet performs a web search for each open trade's market topic and returns recent news articles relevant to the market question
  3. News events estimated to shift market probability by >5pp are flagged as material; routine or non-relevant news produces a "not material" verdict without raising an alert
  4. Running `scout news-check` on a portfolio with zero open trades exits cleanly with a "no open trades" message
**Plans**: 1 plan

Plans:
- [ ] 30-01-PLAN.md — `scout/news_checker.py`: `NewsCheckResult` dataclass, `check_news_for_trade()` using Claude Sonnet with web search, materiality threshold (>5pp), `scout news-check` CLI

### Phase 31: News Action Engine
**Goal**: System takes informed actions (HOLD/ADD/EXIT) when news materially shifts a position's fair value
**Depends on**: Phase 30
**Requirements**: REEVAL-01, REEVAL-02, REEVAL-03, REEVAL-04, REEVAL-05, REEVAL-06, REEVAL-07
**Success Criteria** (what must be TRUE):
  1. User can run `scout reeval-news <market_id>` to manually trigger a news-based re-evaluation and receive a `ReEvalResult` with original_fair_value, updated_fair_value, delta_pp, action, and reasoning
  2. System produces a HOLD/ADD/EXIT action deterministically: ADD when delta_pp > +5pp toward position, EXIT when delta_pp > +5pp against position or spread < 3pp, HOLD otherwise
  3. When action is ADD, system logs a new paper trade at current market price
  4. When action is EXIT, system marks the trade as early_exit with exit_reason (news_stop_loss | news_take_profit) and computes realized P&L
  5. User receives a Telegram alert for ADD or EXIT actions containing: market question, original fair value, updated fair value, delta, action, and reasoning
  6. User can compare average P&L of early-exit trades vs hold-to-resolution trades via CLI
**Plans**: 2 plans

Plans:
- [ ] 31-01-PLAN.md — `scout/news_reeval.py`: `ReEvalResult` dataclass, `reeval_on_news(market_id, news_summary)` with Bear/Bull mini-debate (no Calibrator), HOLD/ADD/EXIT thresholds (+5pp toward=ADD, +5pp against or spread<3pp=EXIT)
- [ ] 31-02-PLAN.md — ADD action (log new paper trade at current price) + EXIT action (early_exit tag, exit_reason, realized P&L) + Telegram ADD/EXIT alerts + `scout reeval-news <market_id>` CLI + early-exit vs hold-to-resolution P&L tracking

### Phase 32: News Velocity Scheduler
**Goal**: News detection and re-evaluation run automatically every 15 min during trading hours with cost controls
**Depends on**: Phase 31
**Requirements**: NEWS-04, NEWS-05, NEWS-06
**Success Criteria** (what must be TRUE):
  1. User can start `scout news-daemon` and have news checks fire automatically every 15 minutes between 08:00 and 22:00 local time; no checks fire outside those hours
  2. Daemon automatically calls news_checker then news_reeval for each material event detected — no manual intervention needed
  3. When the hourly API cost cap is reached mid-run, the system skips remaining markets, logs a cutoff message to the console, and sends no partial Telegram alert
  4. Stopping the daemon (Ctrl-C or process kill) exits cleanly without leaving orphaned scheduler jobs
**Plans**: 2 plans

Plans:
- [ ] 32-01-PLAN.md — APScheduler daemon: `scout news-daemon` CLI, 15-min job, 08:00-22:00 window guard, calls news_checker then news_reeval for each material event
- [ ] 32-02-PLAN.md — Hourly cost budget cap: track Sonnet calls per hour, skip remaining markets + log cutoff when cap reached

### Phase 33: News & Live P&L Dashboard
**Goal**: Dashboard shows news event history and live P&L for every open trade
**Depends on**: Phase 32
**Requirements**: NEWS-07, DASH-02
**Success Criteria** (what must be TRUE):
  1. Each open trade row in the dashboard shows the timestamp of the most recent news check and a count of flagged material events
  2. User can expand or view details of flagged news events (market question, summary, direction, magnitude) directly in the dashboard
  3. Open trade rows display a live `current_price` and `unrealized_pnl` value (not "—") sourced from the MTM engine data already stored in SQLite
  4. Resolved and non-open trades are unaffected — live P&L columns show "—" only for trades with no MTM data
**Plans**: 2 plans

Plans:
- [ ] 33-01-PLAN.md — DB schema for `news_check_results` table + FastAPI endpoint extensions (news events per trade) + add `current_price`/`unrealized_pnl` to `PaperTradeOut` API response
- [ ] 33-02-PLAN.md — React dashboard: news check timestamp + flagged event count per open trade row, expandable event details, live current_price/unrealized_pnl columns

---

## Progress

**Execution Order:** 14 → 15 → 16 → 17 → 18 → 19 → 20 → 21 → 22 → 23 → 24 → 25 → 26 → 27 → 28 → 29 → 30 → 31 → 32 → 33

| Phase | Milestone | Plans Complete | Status | Completed |
|-------|-----------|----------------|--------|-----------|
| 1-9. MVP | v1.0 | 19/19 | Complete | 2026-03-30 |
| 10-13. Hardening | v1.1 | 5/5 | Complete | 2026-03-30 |
| 14. Market Data + Filters | v2.0 | 1/1 | Complete | 2026-03-31 |
| 15. Historical Base Rates | v2.0 | 1/1 | Complete | 2026-03-31 |
| 16. Fair Value Engine | v2.0 | 1/1 | Complete | 2026-03-31 |
| 17. Context Aggregation | v2.0 | 1/1 | Complete | 2026-03-31 |
| 18. Adversarial Debate | v2.0 | 2/2 | Complete | 2026-03-31 |
| 19. Pipeline Integration | v2.0 | 2/2 | Complete | 2026-03-31 |
| 20. Paper Trading Logger | v2.0 | 2/2 | Complete | 2026-03-31 |
| 21. Bridge Wiring Fixes | v2.0 | 1/1 | Complete | 2026-04-01 |
| 22. Domain Registry | v2.1 | 1/1 | Complete | 2026-04-06 |
| 23. Domain Profiles | v2.1 | 1/1 | Complete | 2026-04-06 |
| 24. Pipeline Wiring | v2.1 | 2/2 | Complete | 2026-04-06 |
| 25. Category Calibration | v2.1 | 2/2 | Complete | 2026-04-06 |
| 26. Trade Quality Guards | v2.1 | 1/1 | Complete | 2026-04-07 |
| 27. Domain-Aware Prompts | v2.1 | 2/2 | Complete | 2026-04-07 |
| 28. Paper Trade Dashboard | v3.0 | 2/2 | Complete | 2026-04-07 |
| 29. v2.0 Portfolio Management | v3.0 | 2/2 | Complete | 2026-04-07 |
| 30. News Check Engine | 1/1 | Complete    | 2026-04-08 | - |
| 31. News Action Engine | 2/2 | Complete    | 2026-04-08 | - |
| 32. News Velocity Scheduler | 2/2 | Complete    | 2026-04-08 | - |
| 33. News & Live P&L Dashboard | v3.1 | 0/2 | Not started | - |
| 34. Whale Signal Integration | 2/2 | Complete    | 2026-04-08 | - |
| 37. Calibration Visibility | v3.2 | 0/1 | Not started | - |
| 38. Edge Erosion Scatter | v3.2 | 0/2 | Not started | - |
| 39. Profit Distribution | v3.2 | 0/2 | Not started | - |

### Phase 34: Whale Signal Integration

**Goal:** Whale signals from large Polymarket wallets are integrated into the news velocity pipeline — boosting conviction in re-evaluation decisions, exposed via CLI on-demand scan, and surfaced in the dashboard for every open trade.
**Requirements**: WHALE-01, WHALE-02, WHALE-03, WHALE-04, WHALE-05
**Depends on:** Phase 33
**Plans:** 2/2 plans complete

Plans:
- [ ] 34-01-PLAN.md — scout/whale_signals.py module + reeval prompt injection + daemon wiring + scout whale-check CLI
- [ ] 34-02-PLAN.md — GET /paper-trades/whale-signals FastAPI endpoint + PaperTradesPanel whale column

### Phase 35: Migrate news subsystem to Gemini Flash-Lite

**Goal:** news_checker and news_reeval use Gemini 2.5 Flash-Lite as primary LLM provider (with Claude CLI fallback) to eliminate Claude Max token burn on non-critical monitoring paths
**Requirements**: LLM provider dispatch in news_checker/news_reeval, gemini_client module, config flags, backward compatibility with SCOUT_NEWS_LLM=claude default
**Depends on:** Phase 34
**Plans:** 2/2 plans complete

Plans:
- [ ] 35-01-PLAN.md — scout/llm/gemini_client.py + google-generativeai dependency + Settings config fields
- [ ] 35-02-PLAN.md — news_checker + news_reeval provider dispatch + news_daemon startup log + ARCHITECTURE.md

### Phase 36: Migrate context_engine to Gemini 2.5 Flash with Grounding

**Goal:** context_engine uses Gemini 2.5 Flash with google_search grounding as primary LLM provider (with Claude CLI fallback), controlled by SCOUT_CONTEXT_LLM env var, while preserving ContextReport contract and keeping debate.py on Claude-only
**Requirements**: CTX-GEMINI-01, CTX-GEMINI-02, CTX-GEMINI-03, CTX-GEMINI-04
**Depends on:** Phase 35
**Plans:** 4/4 plans complete

Plans:
- [ ] 36-01-PLAN.md — GeminiGroundedResult dataclass + call_gemini_grounded_json() with grounding in gemini_client.py
- [ ] 36-02-PLAN.md — Settings.scout_context_llm + ContextReport.llm_provider + PaperTradeLogRow.context_llm_provider + migration script
- [ ] 36-03-PLAN.md — _build_context_prompt + _generate_context_claude + _generate_context_gemini + dispatch refactor + paper_trader wiring
- [ ] 36-04-PLAN.md — Integration tests + ARCHITECTURE.md multi-provider table + human verification checkpoint

### Phase 37: Calibration Visibility in Paper Trades Panel
**Goal:** User can see Brier scores by category directly in the paper trades panel, with sufficiency gating so noisy small-sample categories are visually de-emphasized
**Depends on:** Phase 36
**Requirements**: CALVIS-01, CALVIS-02
**Success Criteria** (what must be TRUE):
  1. User opens the React dashboard paper trades panel and sees an embedded calibration section powered by the existing `/calibration` endpoint — no new backend endpoint required
  2. Each category row shows its Brier score, sample count (n), and directional bias, rendered via the existing `CalibrationChart` component
  3. Categories with fewer than 20 resolved paper trades are rendered in a muted/gray style with an "insufficient data" label and are excluded from any aggregate "overall calibration" summary stat
  4. A top-level "Overall Brier" KPI card shows the volume-weighted average Brier across sufficient categories only, with a tooltip explaining the sufficiency threshold
  5. When zero categories meet the sufficiency bar, the panel displays a clear "Calibration data accumulating — need ≥20 resolved trades per category" empty state instead of a broken chart
**Plans**: 1 plan

Plans:
- [ ] 37-01-PLAN.md — Import `CalibrationChart` into `PaperTradesPanel`, add `useQuery` for `/calibration`, implement sufficiency gate (n≥20), muted styling for insufficient categories, volume-weighted overall Brier KPI card, empty state

### Phase 38: Edge Erosion vs Repricing Scatter
**Goal:** User can distinguish between trades where edge eroded due to slippage/bad entry versus trades where edge "eroded" because the market repriced toward fair value (a win, and a Phase 31 take-profit candidate)
**Depends on:** Phase 37
**Requirements**: EDGEVIS-01, EDGEVIS-02, EDGEVIS-03
**Success Criteria** (what must be TRUE):
  1. `/paper-trades/stats` response is extended with an `edge_trajectory` array containing per-trade objects with `condition_id`, `market_question`, `initial_edge_pp`, `current_edge_pp`, `entry_price`, `current_price`, `status`, and `pnl_usd` — sourced from the Phase 29 MTM engine, not recomputed
  2. A new `<EdgeTrajectoryChart />` React component renders a Recharts ScatterChart with X=initial edge (pp), Y=current edge (pp), and a y=x reference line
  3. Points are colored by P&L sign (green=profit, red=loss, gray=open with no MTM), NOT by edge direction — this separates "good erosion" (market repriced in our favor, positive P&L) from "bad erosion" (slippage/adverse move, negative P&L)
  4. Points below the y=x line with positive P&L are visually flagged as "repricing wins" and counted in a summary stat shown above the chart
  5. Tooltip on hover shows market question, entry vs current price, initial vs current edge, and current P&L
  6. Component is embedded in `PaperTradesPanel` below the calibration section from Phase 37
**Plans**: 2 plans

Plans:
- [ ] 38-01-PLAN.md — Extend `/paper-trades/stats` with `edge_trajectory` array (pull from MTM snapshot table, compute current_edge = calibrated_prob − current_price for open positions, lock at exit for closed)
- [ ] 38-02-PLAN.md — Build `<EdgeTrajectoryChart />` Recharts component with y=x reference line, P&L-based coloring, repricing-win summary stat, tooltip, and wire into `PaperTradesPanel`

### Phase 39: Profit Distribution & Outlier Dependency Analysis
**Goal:** User can verify whether positive ROI comes from consistent small wins or from a few outlier trades, via Profit Factor, Expectancy, P&L histogram, and edge-vs-P&L scatter
**Depends on:** Phase 38
**Requirements**: DISTVIS-01, DISTVIS-02, DISTVIS-03
**Success Criteria** (what must be TRUE):
  1. A new `<ProfitDistributionChart />` React component renders two side-by-side panels: (a) a Recharts ScatterChart of initial edge (X) vs realized P&L (Y) with WIN/LOSS/OPEN color coding, and (b) a BarChart histogram of P&L bucketed into configurable ranges (-$50, -$25, -$10, 0, +$10, +$25, +$50, +$50+)
  2. Above the charts, three KPI cards display: **Profit Factor** (sum wins / |sum losses|), **Expectancy per trade** (mean P&L including losers, in USD), and **Outlier dependency ratio** (top-3 trades' P&L / total P&L)
  3. Profit Factor card is color-coded: red <1.3, amber 1.3–1.5, yellow 1.5–2.0, green >2.0, with a tooltip explaining interpretation bands
  4. Outlier dependency ratio card shows a warning badge when top-3 trades contribute more than 60% of total P&L (indicating variance-driven returns, not edge-driven)
  5. All stats are computed from existing `api.paperTrades()` data on the frontend — no new backend endpoint required
  6. When fewer than 10 resolved trades exist, the panel shows an "insufficient sample" empty state instead of misleading stats
  7. Component is embedded in `PaperTradesPanel` below the edge erosion chart from Phase 38
**Plans**: 2 plans

Plans:
- [ ] 39-01-PLAN.md — Build `<ProfitDistributionChart />` Recharts component with scatter + histogram panels, Profit Factor / Expectancy / Outlier Dependency KPI cards, color-coded bands, sufficiency gate (n≥10)
- [ ] 39-02-PLAN.md — Wire `<ProfitDistributionChart />` into `PaperTradesPanel` below edge erosion chart, pass existing paperTrades query data, add empty-state handling


---

*Created: 2026-03-31*
*v2.1 section added: 2026-04-06*
*v3.0 section added: 2026-04-07*
*v3.0 shipped: 2026-04-08*
*v3.1 section added: 2026-04-08*
*v3.1 expanded to 4 phases (30-33): 2026-04-08*
*Phase 34 planned: 2026-04-08*
*Phase 36 planned: 2026-04-10*
*v3.2 section added: 2026-04-10*