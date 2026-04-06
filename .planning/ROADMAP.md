# Roadmap: Polymarket Scout v2.0

## Milestones

- ✅ **v1.0 MVP** — Phases 1-9 (shipped 2026-03-30)
- ✅ **v1.1 Self-Improving Intelligence & Production Hardening** — Phases 10-13 (shipped 2026-03-30)
- ✅ **v2.0 Calibrated Fair Value Engine + Multi-Agent Adversarial Debate** — Phases 14-21 (shipped 2026-04-01)
- 🚧 **v2.1 Domain Specialization Engine** — Phases 22-25 (in progress)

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

### 🚧 v2.1 Domain Specialization Engine (In Progress)

**Milestone Goal:** Replace generic one-size-fits-all prompts with category-specific analysis models, each with domain knowledge, independent Brier tracking, and category-specific base rates.

- [x] **Phase 22: Domain Registry** - Define DomainProfile type and slug-to-profile lookup registry with 106 politics slugs wired (completed 2026-04-06)
- [x] **Phase 23: Domain Profiles** - Implement politics-specialized and default fallback domain profiles (completed 2026-04-06)
- [x] **Phase 24: Pipeline Wiring** - Inject domain profiles into context_engine and debate agents automatically (completed 2026-04-06)
- [x] **Phase 25: Category Calibration** - Per-category base rate filtering with fallback and CLI flag
 (completed 2026-04-06)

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

---

### Phase 22: Domain Registry
**Goal**: The system has a typed DomainProfile contract and a registry that resolves any Polymarket category slug to the correct profile, with all 106 politics slugs returning the politics profile
**Depends on**: Phase 21
**Requirements**: DOM-01, DOM-02, DOM-03
**Success Criteria** (what must be TRUE):
  1. Developer can import DomainProfile and instantiate it with all required fields (name, display_name, context_system_prompt, context_focus_areas, bear_domain_guidance, bull_domain_guidance, calibrator_domain_guidance, category_slugs, base_rate_adjustment) — no runtime errors
  2. Calling `get_domain_profile("electoral-politics")` returns the politics DomainProfile; calling it with an unknown slug returns the default profile, never raises
  3. All 106 politics category slugs (the same whitelist used in filters.py) resolve to the politics profile without hitting the default fallback
**Plans**: 1 plan

Plans:
- [x] 22-01-PLAN.md -- DomainProfile dataclass + get_domain_profile registry with 106 politics slugs

### Phase 23: Domain Profiles
**Goal**: Two concrete domain profiles exist — a politics-specialized profile with domain-specific prompting guidance, and a default profile that reproduces current generic behavior identically
**Depends on**: Phase 22
**Requirements**: SPEC-01, SPEC-02, SPEC-03
**Success Criteria** (what must be TRUE):
  1. The politics profile's context_focus_areas includes guidance on polls, fundraising, procedural stage, institutional factors, and comparable elections/votes — visible in the returned dataclass
  2. The politics profile's bear and bull guidance cover the specified risk/success signals (procedural friction, coalition strength, etc.) and the calibrator guidance addresses procedural weighting and election-vs-legislation distinction
  3. Running `scout analyze <market>` on a market with an unknown category produces identical output to the pre-v2.1 run — default profile causes no behavioral change
**Plans**: 1 plan

Plans:
- [x] 23-01-PLAN.md — Politics profile content + default profile neutral verification tests

### Phase 24: Pipeline Wiring
**Goal**: Domain profiles flow automatically through the full analysis pipeline — context_engine and debate agents receive domain-specific guidance for politics markets, and no guidance (None) for unknown categories
**Depends on**: Phase 23
**Requirements**: WIRE-01, WIRE-02, WIRE-03
**Success Criteria** (what must be TRUE):
  1. Running `scout analyze <politics-market-url>` produces a context report whose system prompt contains the politics profile's focus areas — verifiable via debug log or test mock inspection
  2. Running `scout analyze <politics-market-url>` produces a debate where the bear agent received politics-specific bear guidance and the bull agent received bull guidance — verifiable via debug log or test mock inspection
  3. Running `scout analyze <unknown-category-url>` completes without error and produces identical behavior to pre-v2.1 runs — None is passed through cleanly to both context_engine and debate
**Plans**: 2 plans

Plans:
- [ ] 24-01-PLAN.md — Wire domain_profile parameter into generate_context_report and run_debate agent prompts
- [ ] 24-02-PLAN.md — Wire get_domain_profile lookup into analyze_market pipeline + integration tests

### Phase 25: Category Calibration
**Goal**: Users can compute and inspect base rates filtered to a specific Polymarket category, with automatic fallback to global rates when a bucket lacks sufficient samples
**Depends on**: Phase 22 (category slugs defined in registry)
**Requirements**: CALS-01, CALS-02, CALS-03, CALS-04
**Success Criteria** (what must be TRUE):
  1. Running `scout base-rates show --category electoral-politics` returns a calibration table computed only from markets in that category slug, with per-bucket sample counts shown
  2. For a bucket where the category has fewer than 20 samples, the returned rate is the global bucket rate (not the category rate), and the output indicates "global fallback" for that bucket
  3. Running `scout analyze <politics-market-url>` produces a fair value that used the category-specific base rate for the politics bucket (or global fallback if insufficient samples) — not always the global rate
  4. Passing an unrecognized category slug to `scout base-rates show --category <slug>` returns a graceful message (no crash, no empty output) indicating no category-specific data found and falling back to global
**Plans**: 2 plans

Plans:
- [ ] 25-01-PLAN.md — Category-filtered compute_base_rate_table + get_base_rate fallback logic + compute_fair_value category param
- [ ] 25-02-PLAN.md — base-rates show --category CLI flag + pipeline wiring for analyze_market and scan_markets

---

## Progress

**Execution Order:** 14 → 15 → 16 → 17 → 18 → 19 → 20 → 21 → 22 → 23 → 24 → 25
(Phase 25 can run in parallel with 22-24 as it touches base_rates/fair_value independently, but registry slug list is a shared input)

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
| 24. Pipeline Wiring | 2/2 | Complete    | 2026-04-06 | - |
| 25. Category Calibration | 2/2 | Complete    | 2026-04-06 | - |

### Phase 26: Trade Quality Guards

**Goal:** Paper trades only enter positions where realistic execution is confirmable — spread filter switches to fail-closed (no CLOB data = reject), and position cap remains at 20 concurrent open trades
**Requirements**: TQG-01, TQG-02
**Depends on:** Phase 25
**Plans:** 1/1 plans complete

Plans:
- [ ] 26-01-PLAN.md — Flip spread filter to fail-closed (spread=None rejects) + verify position cap

### Phase 27: Domain-Aware Prompts

**Goal:** Politics domain profile has substantive expert guidance strings (not placeholders) that meaningfully steer context/bear/bull/calibrator agents; scan output shows per-domain performance breakdown; `scout domain show` CLI command enables prompt inspection
**Requirements**: DAP-01, DAP-02
**Depends on:** Phase 26
**Plans:** 1/2 plans executed

Plans:
- [ ] 27-01-PLAN.md — Enrich _POLITICS_PROFILE with expert-level guidance strings + `scout domain show` CLI command
- [ ] 27-02-PLAN.md — Per-domain breakdown table in `scout scan` Rich console output

---

*Created: 2026-03-31*
*v2.1 section added: 2026-04-06*
