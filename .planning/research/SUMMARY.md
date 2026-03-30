# Project Research Summary

**Project:** Polymarket Scout v1.1 — Self-Improving Intelligence & Production Hardening
**Domain:** Prediction market analysis + autonomous prompt optimization (v1.1 additions to working v1.0)
**Researched:** 2026-03-30
**Confidence:** HIGH

## Executive Summary

Polymarket Scout v1.0 is a working 4-stage pipeline (scan → analyze → trade → notify) built on Python/FastAPI/SQLite/React. The v1.1 milestone extends it with five categories of work: production bug fixes (zero-size trades, duplicate positions), performance improvements (parallel Claude CLI execution), calibration infrastructure (Brier score per category), and two autonomous agents (nightly auto-tune, daily position re-evaluation). The research confirms this is an integration project — no new architectural paradigms, no new runtimes, minimal new dependencies. The system is already close to production quality; v1.1 makes it self-improving.

The recommended approach mirrors what the two leading Polymarket AI systems (Polystrat, Polymarket Quant Trader) have proven in production: use Brier score as the objective function for prompt optimization, prioritize short-term markets to compress the calibration feedback loop, and store prompt versions in git for rollback. The implementation stack adds only two new Python packages (scikit-learn for Brier computation, GitPython for auto-commit). All agent execution uses the Claude CLI subprocess pattern already established in v1.0 — no LangChain, no vector DBs, no additional infrastructure.

The dominant risks are concurrency-related: parallelizing Claude CLI calls through asyncio requires careful SQLAlchemy session isolation (one session per thread, not a shared session), a dedicated ThreadPoolExecutor for Claude workers, proper semaphore placement in the event loop (not inside executor threads), and explicit zombie process cleanup on Windows. The auto-tune agent carries secondary risk from circular feedback and thin sample sizes — both addressable with minimum-sample guards (N≥20 per category), per-run correction caps (±10%), and git-backed rollback.

---

## Key Findings

### Recommended Stack

The v1.1 stack is the v1.0 stack plus two targeted additions. The existing runtime (Python 3.12, FastAPI, SQLAlchemy 2.0 + SQLite WAL, APScheduler, React 19 + Vite + Recharts, python-telegram-bot) requires no changes. The two new Python packages are `scikit-learn>=1.6,<2.0` for `brier_score_loss()` (one function call, no external service) and `GitPython>=3.1.40,<4.0` for auto-commit from the auto-tune agent. No new npm packages are needed — the existing Recharts `LineChart` handles the new Brier chart.

**Core technologies (v1.1 additions):**
- `scikit-learn 1.6-1.8`: Brier score per category — standard implementation, avoids manual formula errors; `brier_score_loss(y_true, y_proba)`; divide stored integer probabilities by 100 before calling
- `GitPython 3.1.46`: Auto-commit prompt versions from nightly agent — cleaner error handling than subprocess git calls; optional (subprocess fallback valid)
- `asyncio.Semaphore` (stdlib): Parallel Claude CLI rate-limiting — gates concurrent Tier 1 calls at `SCOUT_MAX_PARALLEL=3`; must be placed in event loop coroutine, never inside executor thread
- `subprocess.Popen` + dedicated `ThreadPoolExecutor`: Claude subprocess lifecycle — prevents zombie processes and thread pool starvation
- Windows Task Scheduler (existing): Auto-tune (02:00) and re-eval (12:00) agents — separate from APScheduler daemon to ensure clean process context per agent run

**Critical version note:** `ai_probability` is stored as integer 1–99 in DB. Divide by 100 before `brier_score_loss()`. Do not change storage format.

### Expected Features

The v1.1 feature set has clear priority and strict dependency ordering. The dependency chain is: fix zero-size trades first (A4) → then duplicate prevention (A3) → then parallel analysis (A1) → then token tracking (A2). Calibration (C1) requires short-term market prioritization (B2) to accumulate resolved samples fast enough to be useful. The auto-tune agent (C2) requires C1 Brier data. These dependencies are strict — violating the order creates race conditions or produces meaningless metrics.

**Must have (table stakes):**
- Duplicate position prevention (A3) — basic data integrity; same market appearing twice breaks P&L stats
- Zero-size trade fix (A4) — $0.00 paper trades distort win rate and portfolio P&L
- Token usage logging (A2) — any system consuming a paid API must track its own costs
- Parallel analysis via asyncio.gather (A1) — 60-min sequential scan is unusable at daily frequency; target 20 min
- Brier score per category (C1) — standard calibration metric required before self-improvement loop can operate
- Prompt de-anchoring (B1) — AI returning market-price-mirroring estimates observed in v1.0 production; makes edge detection useless

**Should have (competitive differentiators):**
- Nightly auto-tune agent (C2) — compounding accuracy improvement overnight; mirrors Polymarket Quant Trader's autoresearch loop with Brier as objective
- Daily position re-evaluation agent (C3) — open positions go stale against breaking news; noon re-eval with web search + Telegram alert on >15% drift
- Short-term market priority / SCOUT_SHORT_TERM_BOOST=1.5 (B2) — compresses calibration feedback loop from months to weeks
- Prompt version history in git (bundled with C2) — rollback on regression; auditable improvement trail
- Token usage in Telegram daily digest — cost visibility without dashboard access

**Defer (v2+):**
- Multi-model AI ensemble — tripled cost, dual prompt maintenance burden; better single-model calibration beats this
- Real-time WebSocket position monitoring — prediction market edges are accuracy-based, not latency-based
- Automatic live trading — requires Brier < 0.22, positive paper ROI, win rate > 55% over 30+ resolved trades first
- Cross-platform arbitrage (Kalshi) — legal review required; out of scope per PROJECT.md
- Social/sentiment scraping — high noise, low signal, already priced in; Claude web search covers relevant news

### Architecture Approach

This is an integration architecture — five features wire into the existing 4-stage pipeline at specific seams without altering the pipeline's public interface. Pipeline A1/A2 changes touch only `pipeline.py` and `claude_runner.py`. The two agents (C2, C3) run as separate Windows Task Scheduler processes communicating with the main system through the DB (via new `bridge.py` CLI commands) and the filesystem (prompt files). This clean separation means agent failures never corrupt the main daily pipeline, and the agents run on independent schedules (02:00 and 12:00) rather than being embedded in the 08:00/14:00/21:00 scan cycle.

**Major components modified:**
1. `pipeline.py` — Replace sequential Tier 1 `for` loop with `asyncio.gather` + `Semaphore(3)`; Tier 2 stays sequential (5 calls max, no bottleneck to parallelize)
2. `claude_runner.py` — Extract `usage` + `total_cost_usd` from CLI JSON envelope; add `TokenUsage` dataclass; accumulate on runner instance
3. `calibration.py` + `executor.py` + `models.py` — Add `category` column to `calibration_logs`; add `compute_brier_by_category()` method
4. `bridge.py` — Three new Click commands: `export-calibration`, `export-positions`, `import-reeval`
5. `prompts/auto-tune-task.md` + `prompts/reeval-task.md` — New task prompts for Claude Code agents; picked up fresh by `ClaudeRunner.render_prompt()` each invocation with no restart required
6. `models.py` — New `PositionReevalRow` table (separate re-eval history table, not inline updates on `PositionRow`)

**One schema migration required:** ADD `category` (nullable String) to `calibration_logs` before any new trades execute. ADD `position_reevals` table for C3.

### Critical Pitfalls

10 pitfalls identified across 4 categories. The top 5 by severity:

1. **SQLAlchemy session shared across parallel threads** — The current pipeline injects a single `Session` at construction. Adding `asyncio.gather` + `run_in_executor` corrupts the identity map under concurrency. Fix: pass `Engine` to pipeline; each `_analyze_one` task calls `get_session()` locally and closes it in `finally`. Fetch `open_positions` count once before launching parallel tasks and pass as an integer. (Phase 2)

2. **Auto-tune overwrites prompts on insufficient data** — With <20 resolved markets per category, Brier score variance (~±0.07 std error on 5 samples) produces noise masquerading as signal. Fix: enforce N≥20 per category in `auto-tune-task.md`; output `{"category": {"bias": null}}` below threshold; cap correction magnitude at ±10% per run. (Phase 4)

3. **Auto-tune circular feedback drift** — The agent changes the measurement instrument (prompt) while also producing the thing being measured (predictions). Fix: save versioned prompt before overwriting; validate against held-out 10-market test set; auto-revert if Brier worsens; ±10% correction cap limits damage per run. (Phase 4)

4. **Zombie Claude processes on Windows** — `subprocess.run(timeout=N)` raises `TimeoutExpired` but does not reliably terminate the subprocess tree on Windows. In parallel mode, 3 concurrent timeouts leave 3 zombies per failed scan. Fix: use `subprocess.Popen` with explicit `proc.kill()` + `proc.wait()` in `except TimeoutExpired`; periodic `psutil` health check. (Phase 2)

5. **Brier score selection bias** — Calibration log only records predictions that resulted in trades (passed rules engine), producing an optimistic Brier estimate. Fix: log calibration rows after Tier 1 for ALL analyzed markets, tagged `source="tier1_unfiltered"` vs `source="traded"`; use unfiltered rows as auto-tune objective. (Phase 3)

---

## Implications for Roadmap

Based on the dependency chain, migration requirements, and pitfall surface area, a 5-phase build sequence is recommended.

### Phase 1: Production Fixes
**Rationale:** These are pure guard-clause additions with no schema changes and no behavior modifications to existing flows. They unblock everything downstream: without the zero-size fix, duplicate prevention logic encounters $0 ghosts; without duplicate prevention, parallel execution creates race-condition duplicates. All three are also text or single-condition changes — safest things to do first.
**Delivers:** Clean positions table, honest P&L stats, independent AI estimates free of anchoring.
**Addresses:** A4 (zero-size fix), A3 (duplicate prevention), B1 (prompt de-anchoring)
**Avoids:** Race-condition duplicates under later parallelism; anchor bias in all subsequent AI outputs
**Research flags:** No deeper research needed — these are single guard-clause changes in known files (`executor.py`, `sizing.py`, `prompts/tier1_scan.md`).

### Phase 2: Performance & Observability
**Rationale:** Parallelism is a pipeline refactor that must be validated in isolation before calibration infrastructure is layered on. Token tracking is bundled here because it touches the same files (`claude_runner.py`, `pipeline.py`). Four of the ten identified pitfalls cluster in this phase.
**Delivers:** Scan time drops from ~60 min to ~20 min; per-run cost visibility in Telegram daily digest.
**Addresses:** A1 (parallel analysis), A2 (token tracking)
**Avoids:** Session corruption (Pitfall 1 — session-per-task), ThreadPool starvation (Pitfall 2 — dedicated executor), wrong-level semaphore (Pitfall 3 — placed in coroutine not executor), zombie processes (Pitfall 4 — Popen + explicit cleanup)
**Research flags:** Highest-risk phase. Recommended build order within phase: session isolation first → dedicated executor → semaphore placement → zombie cleanup. Run integration test with `SCOUT_MAX_PARALLEL=3` before proceeding to Phase 3.

### Phase 3: Calibration Infrastructure
**Rationale:** Schema migration required (add `category` to `calibration_logs`). Must run before any new trades execute to ensure complete data from the start. Short-term market priority (B2) is bundled here because without it, the resolved-market sample grows too slowly to feed Phase 4 agents.
**Delivers:** Per-category Brier score computation, dashboard chart, faster calibration data accumulation, `tier1_unfiltered` calibration source tagging.
**Addresses:** C1 (Brier per category), B2 (short-term market priority)
**Avoids:** Selection bias in Brier score (Pitfall 7 — log tier1_unfiltered rows); perverse incentives from composite score boost (Pitfall 10 — decouple `calibration_priority` from `composite_score`)
**Research flags:** Schema migration on SQLite — DROP+RECREATE is acceptable on a personal tool but must be scripted. Dashboard chart uses existing Recharts `LineChart`; no new npm deps.

### Phase 4: Self-Improving Agents
**Rationale:** Both agents require Phase 3 data to be meaningful. C2 (auto-tune) needs Brier-by-category as its objective function — without it the agent has no signal. C3 (re-eval) benefits from having several open positions. Most complex features; isolating them here means failures don't block earlier functionality.
**Delivers:** Nightly prompt improvement without manual intervention; midday position re-assessment with Telegram alerts on significant news (>15% probability drift with explicit news evidence required).
**Addresses:** C2 (auto-tune agent + prompt versioning), C3 (re-eval agent)
**Avoids:** Thin-sample auto-tune (Pitfall 5 — N≥20 gate), circular drift (Pitfall 6 — ±10% cap + rollback), re-eval false-positive flood (Pitfall 9 — 15% threshold + require explicit news evidence), Windows Task Scheduler PATH issue (use absolute path to `claude.cmd`)
**Research flags:** The `auto-tune-task.md` and `reeval-task.md` prompt content is the most consequential artifact in this phase. These must encode data thresholds, correction caps, and validation logic explicitly. Recommend dry-run against an empty DB before scheduling. Consider human-review gate on auto-tune (manual `scout apply-tune` command) for the first 4 weeks until stable Brier improvement is demonstrated.

### Phase 5: Polish & Signal Restoration
**Rationale:** Whale tracker debug (B3) is diagnostic — must inspect raw CLOB response before changing any threshold. Dashboard improvements depend on Phase 3 API being live. Bundling these as a final phase avoids premature optimization.
**Delivers:** Restored whale signal (currently contributing zero to composite score), dashboard polish (Brier chart labels, token usage display, calibration source breakdown).
**Addresses:** B3 (whale tracker debug and threshold fix)
**Avoids:** Fixing the wrong thing in B3 — diagnose raw API response first, then lower threshold from $10K toward $1K–$5K range (community default $500–$1K, not $10K as currently configured)
**Research flags:** B3 fix depends on live API diagnosis. Run `scout` equivalent debug command to inspect raw CLOB response before writing fix code.

### Phase Ordering Rationale

- **Dependencies are strict:** A4 before A3 before A1 is enforced by race condition logic, not just convention. C2 requires C1 Brier data to have any signal. B2 is operationally required by C1 (sample accumulation speed).
- **Schema migration before new trades:** C1 adds a `category` column to `calibration_logs`. Migrating before any v1.1 trades execute ensures complete data from day one.
- **Agents are external processes, not pipeline stages:** C2 and C3 follow the pattern: Task Scheduler → `claude -p < prompts/task.md` → `bridge.py` CLI → DB. This keeps `run_daily_async()` clean and agent failures isolated from scan pipeline.
- **Tier 2 stays sequential:** Only Tier 1 (~50 candidates) is parallelized. Tier 2 (max 5 Opus calls, already priority-ordered by edge) gains minimal speedup and requires buffering all Tier 1 results before dispatch. Defer to v1.2 if needed.

### Research Flags

Phases needing deeper research during planning:
- **Phase 2 (Parallel Analysis):** Four concurrency pitfalls cluster here. Before coding, confirm the exact session injection point in `AnalysisPipeline.__init__` and enumerate all `run_in_executor` call sites to prevent pool starvation. High implementation risk despite straightforward pattern.
- **Phase 4 (Auto-Tune + Re-Eval Agents):** The `auto-tune-task.md` prompt structure is the most consequential artifact. It must encode the N≥20 gate, ±10% correction cap, and validation logic as explicit instructions. Dry-run against empty DB is required before scheduling.

Phases with standard patterns (skip research-phase):
- **Phase 1 (Production Fixes):** Pure guard clauses in known files. No research needed.
- **Phase 3 (Calibration):** SQLite ALTER TABLE + one new method + one new API endpoint. Well-documented patterns.
- **Phase 5 (Polish):** Dashboard extension using existing Recharts components. Whale threshold adjustment after live diagnosis.

---

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | HIGH | All packages verified against PyPI/official docs as of 2026-03-30. Version ranges confirmed. No conflicts with existing httpx pin. |
| Features | HIGH | Competitive references (Polystrat, Polymarket Quant Trader) verified via web. Technical patterns verified via multiple sources. All features map to concrete code files. |
| Architecture | HIGH | Based on direct reading of existing source files, not inference. Integration points are specific (file + function names). No speculative components. |
| Pitfalls | HIGH | 7 of 10 pitfalls sourced from official docs or GitHub issues with issue numbers. 3 from well-documented asyncio/SQLite patterns (MEDIUM confidence flagged in source). |

**Overall confidence:** HIGH

### Gaps to Address

- **Whale tracker root cause unknown:** B3 fix requires live diagnostic before code changes. Research identifies likely threshold problem ($10K too high, community default is $500–$1K), but raw CLOB API response must be inspected to confirm whether it is a threshold issue, an API change, or a parsing bug. Flag at start of Phase 5.
- **Auto-tune task prompt content:** `auto-tune-task.md` is identified as needed but not written by research. Its effectiveness determines whether C2 produces real improvement or noise. Requires careful iteration during Phase 4 — treat as a design artifact, not just a config file.
- **N≥20 gate timeline:** The minimum resolved market threshold means C2 auto-tune is inert until enough markets resolve per category. With short-term market prioritization (Phase 3), this could take 1–4 weeks depending on trade frequency. System remains functional; auto-tune simply waits. Document this expected delay.
- **Brier selection bias as known technical debt:** Logging calibration only for traded positions is explicitly flagged as acceptable for v1.1 if noted, but must be fixed before any live trading decisions. The `tier1_unfiltered` source tagging in Phase 3 is the mitigation — validate it is implemented correctly before enabling C2.

---

## Sources

### Primary (HIGH confidence)
- [Claude Code Agent SDK — cost-tracking](https://platform.claude.com/docs/en/agent-sdk/cost-tracking) — `total_cost_usd` + `usage` field schema confirmed
- [Claude Code CLI reference](https://code.claude.com/docs/en/cli-reference) — `--bare`, `--max-turns`, `--max-budget-usd`, `--dangerously-skip-permissions` flags confirmed
- [scikit-learn 1.8.0 docs — brier_score_loss](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.brier_score_loss.html) — function signature, `y_proba` parameter confirmed
- [SQLAlchemy 2.0 — Session Basics](https://docs.sqlalchemy.org/en/20/orm/session_basics.html) — Session thread safety explicitly documented
- [Python asyncio-sync docs](https://docs.python.org/3/library/asyncio-sync.html) — Semaphore must not be used for OS thread synchronization
- [SQLite WAL Documentation](https://www.sqlite.org/wal.html) — single concurrent writer limitation confirmed
- [GitPython 3.1.46 PyPI](https://pypi.org/project/GitPython/) — version confirmed Jan 2026
- [Python concurrent.futures docs](https://docs.python.org/3/library/concurrent.futures.html) — ThreadPoolExecutor default pool size (min(32, cpu_count + 4))

### Secondary (MEDIUM confidence)
- [anthropics/claude-code Issue #18666](https://github.com/anthropics/claude-code/issues/18666) — zombie Claude processes on Windows (GitHub issue)
- [anthropics/claude-agent-sdk-python Issue #208](https://github.com/anthropics/claude-agent-sdk-python/issues/208) — Windows stdin buffering hang with asyncio subprocess API
- [Polystrat / Olas — "Introducing Polystrat"](https://olas.network/blog/introducing-polystrat-an-autonomous-ai-prediction-agent-on-polymarket) — competitor reference; 4,200+ trades, 59-64% win rate
- [Polymarket Quant Trader — Termo](https://termo.ai/skills/polymarket-quant-trader) — competitor reference; Brier score 0.18 in production
- [polymarket-whales open source tracker](https://github.com/al1enjesus/polymarket-whales) — community default $500 threshold vs our $10K
- [SQLAlchemy Discussion #10362](https://github.com/sqlalchemy/sqlalchemy/discussions/10362) — session sharing across threads
- [Polymarket CLOB Trades API docs](https://docs.polymarket.com/developers/CLOB/trades/trades-overview) — whale tracking endpoint confirmed

### Tertiary (LOW confidence)
- [On misconceptions about the Brier score](https://pmc.ncbi.nlm.nih.gov/articles/PMC12818272/) — small sample standard error estimate (~0.07 on N=5)
- [Do prediction markets produce well-calibrated probability forecasts?](https://people.duke.edu/~clemen/bio/Published%20Papers/45.PredictionMarkets-Page&Clemen-EJ-2013.pdf) — short-term markets more efficiently priced near resolution
- [Self-evolving autonomous agent retraining — OpenAI Cookbook](https://developers.openai.com/cookbook/examples/partners/self_evolving_agents/autonomous_agent_retraining) — circular feedback mitigation patterns

---

*Research completed: 2026-03-30*
*Ready for roadmap: yes*
