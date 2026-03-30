# Feature Research

**Domain:** Self-improving prediction market intelligence system (v1.1 milestone additions)
**Researched:** 2026-03-30
**Confidence:** HIGH (competitive references verified via web; technical patterns verified via multiple sources)

---

## Competitive Context

Two reference systems inform what "real edge" looks like in 2026.

**Polystrat (Olas/Pearl)** — Autonomous Polymarket trading agent, launched Feb 2026. 4,200+ trades in first month, individual trade returns up to 376%, 37% of agents profitable. Focuses on markets resolving in under 4 days. Win rate 59-64% in tech-specific markets. Does not attempt arbitrage — uses news, sentiment, and economic indicators for live probability adjustment. Monitors thousands of markets simultaneously. Key design: short-term market focus compresses the feedback loop so the agent improves faster.

**Polymarket Quant Trader (Termo)** — Three-module system: EV-based signal trading, autoresearch loop, and cross-platform arbitrage. The autoresearch loop is an overnight hill-climbing optimizer that uses Brier score as its objective function, with a single source-of-truth prompt/strategy file and versioned checkpoints for rollback. Current production Brier score: **0.18** (baseline random: 0.25, professional: sub-0.12, superforecaster: 0.086). Each quant module is built as a pure function with no side effects — importable independently.

**Baseline reference (2026):**
- 30%+ of Polymarket wallets now use AI agents
- 14 of 20 most profitable wallets are bots
- Real edge sources: execution speed, long-tail market analysis, self-improving prompts

---

## Feature Landscape

### Table Stakes (Users Expect These)

Features the v1.1 system needs to function correctly. These fix broken behavior or add infrastructure that the self-improvement loop depends on. Missing any of these = system produces unreliable data.

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| Duplicate position prevention | Positions table shows same market twice — basic data integrity failure | LOW | Check `condition_id` before INSERT in `paper_trader.py`; single guard clause |
| Zero-size trade fix | $0.00 trades pollute portfolio and distort P&L stats and win rate | LOW | Kelly returns 0 below threshold — gate at `min_trade_usd` before record write in `sizing.py` + `paper_trader.py` |
| Token usage logging per run | Any system consuming a paid API must track its own costs | LOW | `usage` + `total_cost_usd` already in Claude CLI JSON response; parse and aggregate in `claude_runner.py` |
| Parallel analysis (asyncio) | 60-min sequential scan is operationally unusable at daily frequency | MEDIUM | `asyncio.gather()` + `asyncio.Semaphore(3)` in `pipeline.py`; well-documented LLM concurrency pattern; target 20 min |
| Brier score calculation (base) | Standard metric for probability estimation quality; needed before self-improvement loop can operate on real data | MEDIUM | Formula: `(1/N) * Σ(p - o)²`; requires resolved markets with stored AI estimates; both already exist in v1.0 DB |
| Prompt de-anchoring | AI returning market-price-mirroring estimates makes edge detection useless (observed in v1.0 production) | LOW | Prompt-level change only: explicit prohibition on referencing odds, sportsbook lines, implied probability in `tier1_scan.md` |
| Whale tracker fix | Empty whale panel = broken signal source contributing nothing to composite scores | LOW-MEDIUM | Diagnose raw CLOB response first; lower threshold from $10K toward $1K-$5K range; community default is $500-$1K |

### Differentiators (Competitive Advantage)

Features that create compounding returns on accuracy over time. These are what separate a static scanner from a system that improves itself.

| Feature | Value Proposition | Complexity | Notes |
|---------|-------------------|------------|-------|
| Brier score per category (sports/politics/crypto/culture) | Targeted prompt corrections per domain rather than global bias adjustment; identifies precisely where the AI is systematically wrong | MEDIUM | Extension of base Brier calc; breakdown by `category` field already on market records; new dashboard chart |
| Short-term market priority (<30 days expiry) | Compresses calibration feedback loop from months to weeks; directly addresses the empty calibration chart observed in v1.0 | LOW-MEDIUM | Score multiplier (`SCOUT_SHORT_TERM_BOOST=1.5`) applied in `signals.py`; separate filter pass in `market_scanner.py` |
| Nightly auto-tune agent (prompt loop) | Compounding accuracy improvement without manual intervention; mirrors Polymarket Quant Trader's autoresearch loop with Brier score as objective function | HIGH | Requires: Brier data + `export-calibration` CLI + `auto-tune-task.md` prompt + versioned prompt storage; Claude Code as executor via `claude -p --dangerously-skip-permissions` |
| Prompt version history (git-tracked) | Auditable improvement trail; enables rollback on regression; mirrors PromptOps/Git Context Controller patterns established in LLM agent research | LOW | `prompts/versions/` directory + auto-commit by auto-tune agent with descriptive message (e.g., "auto-tune: sports bias -15%") |
| Daily position re-evaluation agent | Open positions become stale against breaking news; re-eval with web search keeps estimates current and triggers exit-or-hold signals | HIGH | Requires: `export-positions` CLI + `reeval-task.md` + `import-reeval` CLI + Telegram alert on >10% estimate drift |
| Token usage in Telegram digest | Cost visibility without dashboard access; operational awareness for unattended daily runs | LOW | Extend existing digest formatter in `telegram.py`; data already captured if token logging is implemented |

### Anti-Features (Commonly Requested, Often Problematic)

| Feature | Why Requested | Why Problematic | Alternative |
|---------|---------------|-----------------|-------------|
| Multi-model AI ensemble (OpenAI + Claude) | Diversify analysis, catch blind spots; top traders use multiple models | Tripled cost; inconsistent prompt contract; two prompt engineering maintenance burdens; "one well-prompted model beats three mediocre ones" (v1.0 decision log; confirmed by research) | Better single-model calibration via auto-tune loop; use category-specific bias corrections instead |
| Real-time position monitoring (WebSocket streaming) | React faster to price movements; feels more professional | Batch prediction markets don't require sub-second reaction; adds infra complexity; edges here come from accuracy, not latency | 15-30 min scan cycle; re-eval agent at noon catches major news within hours |
| Automatic live trading on v1.1 | System is "showing promise"; skip validation | 92.4% of Polymarket wallets are unprofitable; must prove positive paper ROI for 30+ resolved trades first | Success metrics gate: Brier < 0.22, paper ROI positive, win rate > 55% — then v2.0 decision |
| Auto-approve auto-tune prompt changes (no human gate) | Fully autonomous improvement; no friction | A bad Brier run or insufficient resolved-market sample could regress prompts permanently; auto-tune with no safety net is an unrecoverable failure mode | Versioned prompts in git; auto-tune writes candidate; compare Brier before/after on next run; auto-revert if regression detected |
| Cross-platform arbitrage (Kalshi) | Polymarket Quant Trader does it; high-value when it works | Legal review required (Kalshi is US-regulated); arb windows close in seconds; requires exchange accounts on both platforms | Out of scope per PROJECT.md; focus edge on probability estimation quality |
| Social/sentiment analysis (Twitter/Reddit scraping) | More data inputs should improve accuracy | High noise, low signal, already priced in; adds API surface and cost | Web search in existing prompts already captures relevant news context via Claude's tool use |
| Copy trading / auto-follow whales | Whales have edge; follow their entries | Chasing entries after whale already moved price negates the edge you're chasing | Use whale activity as one weighted signal in composite score, not as a trade trigger |

---

## Feature Dependencies

```
[Zero-Size Trade Fix] (A4)
    └──must precede──> [Duplicate Position Prevention] (A3)
                           (A3 dedup logic would re-encounter $0 positions otherwise)

[Duplicate Position Prevention] (A3)
    └──must precede──> [Parallel Analysis] (A1)
                           (concurrent scan runs would both attempt to open same position)

[Parallel Analysis] (A1)
    └──enables──> [Token Usage Tracking] (A2)
                     (per-run totals are unambiguous only after parallelism is defined)

[Brier Score per Category] (C1)
    └──requires──> [Resolved markets with stored AI estimates] (v1.0, already built)
    └──requires──> [Short-Term Market Priority] (B2)
                       (without short-term focus, calibration table stays empty for months)

[Nightly Auto-Tune Agent] (C2)
    └──requires──> [Brier Score per Category] (C1)
    └──requires──> [export-calibration CLI] (new bridge.py command)
    └──requires──> [Prompt Version History] (prompts/versions/ directory)
    └──enhances──> [Prompt De-Anchoring] (B1)
                       (B1 is static; C2 makes anchor-avoidance rules dynamic and category-aware)

[Daily Position Re-Evaluation Agent] (C3)
    └──requires──> [export-positions CLI] (new bridge.py command)
    └──requires──> [import-reeval CLI] (new bridge.py command)
    └──enhances──> [Telegram Notifications] (v1.0, adds new alert type for >10% drift)

[Whale Tracker Fix] (B3)
    └──requires──> [Raw API response logging] (diagnostic step — inspect before fixing threshold)
    └──enhances──> [Composite Signal Score] (v1.0, restores broken signal input)
```

### Dependency Notes

- **A4 before A3:** Fix $0 trades first. The duplicate check in A3 is a pre-INSERT guard — if $0 positions are still being written, A3 may incorrectly block valid re-entries after a $0 ghost. Eliminate the ghost first.
- **A3 before A1:** Parallel execution means 2-3 `analyze_market()` calls for the same market can arrive simultaneously. Without the dedup guard, all 3 write a position. This is a race condition, not just a logic error.
- **C1 requires B2 (operationally):** B2 doesn't block C1 technically, but without short-term market prioritization the resolved-market sample grows too slowly to be meaningful. Targeting <30 day markets compresses the calibration feedback loop from months to weeks.
- **C2 requires C1:** The nightly loop's objective function IS Brier score per category. No Brier data = no signal = no correction factors = the auto-tune agent generates meaningless bias corrections.
- **C2 enhances B1:** B1 is a one-time static prompt improvement. C2 makes it a living system — it learns category-specific anchoring patterns and updates the prompt accordingly each night.

---

## v1.1 Build Sequence

### Phase 1: Quick Fixes (Day 1) — Unblock everything

- A4: Zero-size trade fix
- A3: Duplicate position prevention
- B1: Prompt de-anchoring

Immediate value: clean positions, independent AI estimates, zero broken paper trades.

### Phase 2: Performance (Day 2) — Make it fast

- A1: Parallel analysis (asyncio + semaphore)
- A2: Token usage tracking

Immediate value: scan in 20 minutes instead of 60, cost visibility.

### Phase 3: Calibration Infrastructure (Day 3) — Build the feedback loop

- C1: Brier score per category (calculation + dashboard chart)
- B2: Short-term market priority (filter + composite score boost)

Immediate value: real quality metric, faster calibration data accumulation.

### Phase 4: Self-Improving Loop (Days 4-5) — Make it intelligent

- C2: Nightly auto-tune agent (prompt versioning + Claude Code task)
- C3: Daily position re-evaluation agent (export/import bridge + Telegram alerts)

Immediate value: system improves overnight without manual intervention.

### Phase 5: Whale Fix + Polish (Day 6) — Restore broken signal

- B3: Whale tracker debug and fix
- Dashboard improvements (Brier chart, token usage display)

---

## Feature Prioritization Matrix

| Feature | User Value | Implementation Cost | Priority |
|---------|------------|---------------------|----------|
| Duplicate position prevention (A3) | HIGH | LOW | P1 |
| Zero-size trade fix (A4) | HIGH | LOW | P1 |
| Prompt de-anchoring (B1) | HIGH | LOW | P1 |
| Parallel analysis (A1) | HIGH | MEDIUM | P1 |
| Brier score per category (C1) | HIGH | MEDIUM | P1 |
| Short-term market priority (B2) | MEDIUM | LOW | P1 |
| Token usage tracking (A2) | MEDIUM | LOW | P1 |
| Nightly auto-tune agent (C2) | HIGH | HIGH | P1 |
| Daily position re-eval agent (C3) | HIGH | HIGH | P1 |
| Prompt version history (git-tracked) | MEDIUM | LOW | P1 (bundled with C2) |
| Whale tracker debug (B3) | MEDIUM | LOW-MEDIUM | P2 |
| Token usage in Telegram digest (A2 extension) | LOW | LOW | P2 |

**Priority key:**
- P1: Must have for v1.1 — directly serves the milestone goal
- P2: Should have, add in final polish phase
- P3: Nice to have, future consideration

---

## Competitor Feature Analysis

| Feature | Polystrat (Olas) | Polymarket Quant Trader (Termo) | Our v1.1 Approach |
|---------|-----------------|--------------------------------|-------------------|
| Self-improving loop | NLP strategy adaptation (mechanism not public) | Overnight hill-climb optimizer; Brier score as objective; single source-of-truth file with versioned checkpoints | Nightly Claude Code agent; category-Brier as objective; `prompts/versions/` git-tracked |
| Calibration metric | Not publicly documented | Brier score 0.18 in production | Per-category Brier; target < 0.22 by week 4 of v1.1 |
| Parallel analysis | Yes (thousands of markets simultaneously) | Not documented | asyncio.gather + Semaphore(3); target 20 min scan time |
| Market focus | Short-term only (<4 days) | Not documented | Prioritize <30 days with `SCOUT_SHORT_TERM_BOOST=1.5` composite multiplier |
| Whale tracking | Not a stated feature | Not documented | CLOB API; lower threshold to $1K-$5K (community default $500-$1K, not $10K) |
| Position re-evaluation | Continuous (live agent) | Not documented | Daily Claude Code task at noon; Telegram alerts on >10% estimate drift |
| Prompt de-anchoring | Unknown — likely baked into agent design | Unknown | Explicit prohibition on odds/sportsbook references added to `tier1_scan.md` |
| Token/cost tracking | Not applicable (runs own infra) | Not documented | Per-run aggregate logged; added to Telegram daily digest |
| Prompt versioning | Not documented | Versioned checkpoints for rollback (mentioned) | `prompts/versions/` directory; auto-commit by auto-tune agent with bias summary message |

---

## Existing v1.0 Features (Not Re-Researched)

The following are built and working in v1.0. Research context retained for completeness; not the focus of v1.1.

- Market scanning (Gamma API), quality filtering, two-tier Claude analysis, edge calculation, composite scoring
- Rules engine (dataclass config), Kelly sizing, slippage model, paper trade execution
- Portfolio tracker, resolved market settlement, portfolio snapshots
- Telegram notifications (recommendations + daily digest)
- React dashboard (markets, portfolio P&L, whale panel, calibration chart)
- FastAPI backend (8 endpoints), CLI scripts, APScheduler daemon

---

## Sources

- [Polystrat / Olas — "Introducing Polystrat"](https://olas.network/blog/introducing-polystrat-an-autonomous-ai-prediction-agent-on-polymarket)
- [Polystrat on Pearl](https://www.pearl.you/polystrat)
- [AI agents rewriting prediction market trading — CoinDesk, March 2026](https://www.coindesk.com/tech/2026/03/15/ai-agents-are-quietly-rewriting-prediction-market-trading)
- [Polymarket Quant Trader — Termo](https://termo.ai/skills/polymarket-quant-trader)
- [Polymarket accuracy and Brier benchmarks — brier.fyi](https://brier.fyi/charts/polymarket/)
- [Brier score implementation and calibration — neptune.ai](https://neptune.ai/blog/brier-score-and-model-calibration)
- [Polymarket CLOB trades API docs](https://docs.polymarket.com/developers/CLOB/trades/trades-overview)
- [polymarket-whales open source tracker (default $500 threshold)](https://github.com/al1enjesus/polymarket-whales)
- [asyncio Semaphore for LLM concurrency — rednafi.com](https://rednafi.com/python/limit-concurrency-with-semaphore/)
- [PromptOps: git-native prompt versioning](https://medium.com/@jision/i-built-promptops-git-native-prompt-management-for-production-llm-workflows-ae49d1faa628)
- [Self-evolving autonomous agent retraining — OpenAI Cookbook](https://developers.openai.com/cookbook/examples/partners/self_evolving_agents/autonomous_agent_retraining)
- [Superforecaster Brier benchmark (0.086) vs LLM (0.103) — Medium](https://medium.com/illuminations-mirror/how-accurate-is-polymarket-compared-to-superforecasters-31d39e3c31c2)

---
*Feature research for: Polymarket Scout v1.1 — Self-Improving Intelligence & Production Hardening*
*Researched: 2026-03-30*
