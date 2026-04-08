# Roadmap: Polymarket Scout v2.0

## Milestones

- ✅ **v1.0 MVP** — Phases 1-9 (shipped 2026-03-30)
- ✅ **v1.1 Self-Improving Intelligence & Production Hardening** — Phases 10-13 (shipped 2026-03-30)
- ✅ **v2.0 Calibrated Fair Value Engine + Multi-Agent Adversarial Debate** — Phases 14-21 (shipped 2026-04-01)
- ✅ **v2.1 Domain Specialization Engine** — Phases 22-27 (shipped 2026-04-07)
- 🚧 **v3.0 Observability & Operational Maturity** — Phases 28-29 (in progress)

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

### v3.0 Observability & Operational Maturity (In Progress)

**Milestone Goal:** Make paper trade performance visible in the dashboard and close the v2.0 portfolio lifecycle gap (MTM, settlement, snapshots).

- [x] **Phase 28: Paper Trade Dashboard** — Paper trade performance panel in React dashboard with KPI cards, domain breakdown, and calibration scatter plot (completed 2026-04-07)
- [x] **Phase 29: v2.0 Portfolio Management** — Mark-to-market engine, settlement, daily snapshots, Telegram digest, and console digest CLI (completed 2026-04-07)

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

### Phase 28: Paper Trade Dashboard
**Goal**: Users can see v2.0 paper trade performance in the React dashboard with KPI summaries, per-domain breakdown, and calibration visualization
**Depends on**: Phase 27
**Requirements**: DASH-01, DASH-02, DASH-03, DASH-04, DASH-05
**Success Criteria** (what must be TRUE):
  1. User opens the dashboard and sees all v2.0 paper trades in a table showing P&L, edge at entry, domain, and resolution outcome — no manual data prep needed
  2. User filters the table by domain and by open/resolved status and sees only matching trades update instantly
  3. User sees 4 KPI cards at the top of the trades panel: win rate, total ROI, total P&L, and open trade count — all computed from live DB data
  4. User sees a per-domain performance table with Brier score, win rate, avg edge, and trade count — confirming which domains generate the most edge
  5. User sees a calibration scatter plot with one dot per resolved trade (predicted probability vs actual outcome) and a diagonal reference line for perfect calibration
**Plans**: 2 plans

Plans:
- [ ] 28-01-PLAN.md — FastAPI endpoints for paper trades + KPI summary + per-domain stats
- [ ] 28-02-PLAN.md — React trades panel: table with filters, KPI cards, domain table, calibration scatter plot

### Phase 29: v2.0 Portfolio Management
**Goal**: Users have a live mark-to-market portfolio where open trades reflect current CLOB prices, resolved trades are settled automatically, daily snapshots capture portfolio state, and a Telegram digest surfaces the summary on demand
**Depends on**: Phase 28
**Requirements**: PORT-01, PORT-02, PORT-03, PORT-04, PORT-05, PORT-06
**Success Criteria** (what must be TRUE):
  1. User runs `scout paper-mtm` and all open v2.0 trades immediately show updated `current_price` and `unrealized_pnl` fetched from the live CLOB midpoint
  2. User runs `scout paper-mtm` and any resolved markets are detected, settled with realized P&L computed, and marked as resolved — no manual step needed
  3. After each MTM run, a new daily portfolio snapshot row is recorded: balance, unrealized P&L, realized P&L, ROI, win rate
  4. User receives a Telegram message with the v2.0 paper portfolio summary: open trade count, unrealized P&L, and ROI
  5. User runs `scout paper-digest` and sees the full portfolio summary printed to the console
**Plans**: 2 plans

Plans:
- [ ] 29-01-PLAN.md — MTM engine: CLOB price fetch + unrealized P&L update + settlement + daily snapshot
- [ ] 29-02-PLAN.md — Telegram digest + scout paper-digest CLI command

---

## Progress

**Execution Order:** 14 → 15 → 16 → 17 → 18 → 19 → 20 → 21 → 22 → 23 → 24 → 25 → 26 → 27 → 28 → 29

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
| 28. Paper Trade Dashboard | 2/2 | Complete    | 2026-04-07 | - |
| 29. v2.0 Portfolio Management | 2/2 | Complete    | 2026-04-07 | - |

---

*Created: 2026-03-31*
*v2.1 section added: 2026-04-06*
*v3.0 section added: 2026-04-07*
