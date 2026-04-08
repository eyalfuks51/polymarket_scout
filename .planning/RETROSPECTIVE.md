# Project Retrospective

*A living document updated after each milestone. Lessons feed forward into future planning.*

## Milestone: v1.0 — MVP

**Shipped:** 2026-03-30
**Phases:** 9 | **Plans:** 19

### What Was Built
- Full 4-stage pipeline: scan → analyze → trade → notify
- Two-tier Claude AI analysis with price-blind prompts (Sonnet scan + Opus deep)
- Paper trading engine with Kelly sizing, slippage modeling, P&L tracking
- React dark-mode trading dashboard with markets, recommendations, portfolio, whale, and calibration panels
- Telegram bot for real-time recommendation alerts and daily digests
- CLI with daily pipeline orchestration and APScheduler daemon

### What Worked
- GSD workflow kept 9 phases and 19 plans on track with clear scope boundaries
- Two-day build pace (2026-03-28 → 2026-03-30) with 110 commits — high velocity
- Price-blind prompt design worked well for preventing AI anchoring bias
- Phase dependency ordering (6 depends on 3, not 5) allowed natural parallelization
- Milestone audit caught two real gaps (calibration scale, 409 UX) that became phases 8-9
- Balanced model profile kept costs reasonable while maintaining quality

### What Was Inefficient
- Phase 3 progress table in STATE.md drifted from actual counts — manual velocity tracking is error-prone
- Some SUMMARY.md files missing one_liner field — extracting accomplishments required reading raw summaries
- Gap closure phases (8, 9) were small fixes that could have been caught in phase-level verification

### Patterns Established
- Two-tier AI analysis with cost cap (max 5 Opus per run) — proven cost-effective pattern
- Price-blind prompts as standard for AI probability estimation
- SQLAlchemy event listener for SQLite WAL pragma — connection-level guarantee
- Click CLI with standalone async helpers defined before commands (prevents Click context dependency)
- FastAPI BackgroundTasks for non-blocking scan triggers
- Tailwind v4 CSS-first config pattern (no tailwind.config.js)

### Key Lessons
1. Milestone audit before completion is valuable — it caught real integration gaps that would have shipped broken
2. Slippage model parameters (0.01-0.03) are placeholder — need real order book validation before live trading
3. STATE.md accumulated context grows unbounded per milestone — should be cleared at milestone boundaries
4. Gap closure phases should be lightweight (1 plan each) — the pattern worked well for targeted fixes

### Cost Observations
- Model mix: ~70% sonnet (GSD agents), ~20% opus (deep analysis, orchestration), ~10% haiku (fast checks)
- Notable: Two-tier pipeline design (Sonnet filter → Opus deep) mirrors the GSD model profile approach

---

## Milestone: v1.1 — Self-Improving Intelligence & Production Hardening

**Shipped:** 2026-03-30
**Phases:** 4 | **Plans:** 5

### What Was Built
- Trade guard clauses: duplicate position prevention + zero-size trade rejection
- Prompt de-anchoring: CONSTRAINTS section forbidding market price references
- Parallel Tier 1 analysis: semaphore-gated asyncio concurrency (3x speed)
- Whale tracker restoration: fixed timestamp ms/s bug + field name mapping
- Position re-evaluation agent: daily Claude-powered re-assessment with Telegram alerts
- `scout reeval` independent CLI command for on-demand position re-evaluation

### What Worked
- TDD RED-GREEN cycle on every plan — caught pre-existing test_rules.py bug early, kept regressions at zero
- Plans were precise and scoped — 4 out of 5 plans had zero deviations
- Phase 11 (parallel) completed in 7 minutes despite being flagged as highest-risk
- Popen refactor for kill-on-cancel was the right call — subprocess.run can't be cancelled in concurrent context
- Optional notifier injection pattern — clean separation, no crash without Telegram config

### What Was Inefficient
- STATE.md velocity metrics didn't auto-populate (still manual) — same issue as v1.0
- CLI tool `milestone complete` didn't extract accomplishments from SUMMARY files — had to populate manually
- Phase 12 research step (live API diagnostic) was in the plan — would have been faster to diagnose first

### Patterns Established
- Guard-clause early-return (None) for skip conditions — proven pattern for trade executor
- Semaphore-gated gather: create tasks with shared semaphore, gather with return_exceptions, filter results
- Optional notifier injection: pass notifier=None to workers, callers create/close around the call
- Non-fatal alert pattern: try/except with logger.warning around notification sends
- Private _invoke method returning raw dict for extra JSON fields beyond typed dataclass

### Key Lessons
1. "Highest-risk" phase (parallel analysis) was actually the fastest — thorough research + precise plan eliminated risk
2. Timestamp unit mismatches (ms vs s) are silent killers — API integrations need explicit unit documentation
3. Independent CLI commands (`scout reeval` separate from `run-daily`) give operational flexibility worth the small abstraction cost
4. Pre-existing test failures should be tracked in a deferred-items file from the start, not just mentioned in summaries

### Cost Observations
- Model mix: ~70% sonnet (GSD agents, reeval), ~20% opus (orchestration), ~10% haiku (checks)
- Sessions: 3 (research, planning, execution)
- Notable: 5 plans in ~62 minutes total — ~12 min/plan average, faster than v1.0's ~25 min/plan

---

## Milestone: v2.1 — Domain Specialization Engine

**Shipped:** 2026-04-07
**Phases:** 6 (22-27, formally scoped 22-25 + 2 bonus) | **Plans:** 9

### What Was Built
- DomainProfile typed contract + 106-slug politics registry (single source of truth, reuses filters.py whitelist)
- Politics expert profile: stage-specific base rates, polling RMSE calibration, procedural friction/momentum signals
- Falsy-guard injection pattern: domain profile flows into context_engine + all 3 debate agents, None-safe
- Per-category base rate calibration: --category CLI flag with 20-sample fallback threshold per bucket
- Fail-closed spread filter: spread=None rejects (reversed quick-10 fail-open decision)
- `scout domain show` CLI + per-domain breakdown table in scan output (bonus Phase 27)

### What Worked
- Audit-first discipline: `audit-milestone` ran before `complete-milestone` — confirmed all 13 requirements satisfied with evidence from 3 sources before archiving
- Falsy-guard injection pattern (if domain_profile and domain_profile.field) handles both None and _DEFAULT_PROFILE identically — zero code duplication, zero backward-compat risk
- TYPE_CHECKING guard for DomainProfile imports in context_engine/debate — circular import risk eliminated at zero runtime cost
- Single-source-of-truth registry: _REGISTRY built from _POLITICS_PROFILE.category_slugs which IS POLITICS_CATEGORIES — stays in sync automatically with filters.py
- Bonus phases (26, 27) scoped and executed beyond original milestone target without scope creep — organized as independent phases with clear goals

### What Was Inefficient
- TQG-01/TQG-02 and DAP-01/DAP-02 implemented in Phases 26/27 but never added to REQUIREMENTS.md — documentation gap creates audit noise
- ROADMAP.md Phase 24/25 progress table rows had malformed columns — not caught until milestone completion
- STATE.md duplicate decision entry (line 130 vs 116) — small state management drift over long milestone
- summary-extract CLI fails with Windows absolute paths — had to fall back to reading SUMMARY.md files directly

### Patterns Established
- Domain specialization via opt-in injection: new capability layers added with Optional params + falsy guards — proven backward-compat extension pattern
- Registry-as-single-source: profile's own category_slugs list IS the registry keys — prevents drift between whitelist and registry
- Fail-closed execution guards: any uncertainty about execution conditions (spread=None) rejects rather than passes

### Key Lessons
1. Bonus phases should be added to REQUIREMENTS.md immediately to avoid audit noise — "implemented but undocumented" is a recurring pattern worth preventing at phase creation time
2. CLI rendering verification (Rich ANSI) can't be automated non-interactively on Windows — document as human-needed in PLAN.md success criteria rather than discovering it in verification
3. The TYPE_CHECKING import guard is a clean pattern for optional deep dependencies — avoids circular imports without runtime overhead

### Cost Observations
- Model mix: ~65% sonnet (GSD orchestration), ~30% opus (deep phase planning), ~5% haiku
- Sessions: ~5 sessions over 2 days
- Notable: 63 commits across 6 phases in 2 days — ~10 commits/phase average, tight execution

---

## Milestone: v3.0 — Observability & Operational Maturity

**Shipped:** 2026-04-08
**Phases:** 2 (28-29) | **Plans:** 4

### What Was Built
- FastAPI `/paper-trades` + `/paper-trades/stats` endpoints with domain_label additive SQLite migration
- React PaperTradesPanel: filterable trade table (domain + status), 4 KPI cards, per-domain Brier/win-rate table, calibration scatter plot (Recharts ScatterChart)
- MTM engine (`run_mtm()`): per-trade try/except for fault isolation, CLOB midpoint fetch, unrealized P&L, auto-settlement of resolved markets
- Daily portfolio snapshot recorder: balance, unrealized P&L, realized P&L, ROI, win rate per MTM run
- Telegram portfolio digest auto-fires after `scout paper-mtm`; `scout paper-digest` is read-only SQLite console summary

### What Worked
- Smallest milestone yet (2 phases, 4 plans, 1 day) — tight scope delivered without bloat
- Audit-first discipline confirmed: `v3.0-MILESTONE-AUDIT.md` at `tech_debt` status, 11/11 requirements, 4/4 E2E flows — clean baseline for archiving
- Additive SQLite migration pattern (ALTER TABLE IF NOT EXISTS column) is zero-data-loss and idempotent — established as standard pattern
- Separation of `paper-digest` (read-only SQLite) from `paper-mtm` (live network + writes) is clean operational boundary
- per-trade try/except in run_mtm() maximizes coverage per run even when individual CLOB fetches fail

### What Was Inefficient
- PaperTradeOut.status computed via helper (not DB column) — required manual model construction instead of direct Pydantic serialization; workaround for SQLAlchemy ORM limitations
- Two separate React Query hooks in PaperTradesPanel (filtered trades + unfiltered stats) — documented as intentional but adds subscription complexity
- `current_price`/`unrealized_pnl` written to DB by MTM engine but not surfaced in PaperTradeOut API response — open trades show "—" for live P&L in dashboard (DASH-01 scoping gap)

### Patterns Established
- Two-hook React Query pattern: separate hooks for filtered display data vs aggregate stats — avoids stats flickering on filter changes
- Read-only CLI (paper-digest) vs write CLI (paper-mtm) split: operational clarity, safer for cron/automation
- Additive migration with process-level sentinel: zero overhead per request, zero data loss on column addition

### Key Lessons
1. Scope gaps discovered at audit time (DASH-01 live MTM display) should feed directly into next milestone's REQUIREMENTS.md — don't lose them in tech debt comments
2. MTM per-trade isolation (try/except) is mandatory for robustness — CLOB endpoints are flaky, and one bad market should never abort the entire run
3. Recharts ScatterChart with direct dataKey mapping requires upstream DTO shape to match exactly — design API response shape with the chart consumer in mind

### Cost Observations
- Model mix: ~70% sonnet (GSD orchestration + React), ~25% opus (planning), ~5% haiku
- Sessions: 2 sessions over 1 day
- Notable: Full-stack feature (API + DB + React + Telegram + CLI) in 4 plans — most efficient full-stack delivery yet

---

## Cross-Milestone Trends

### Process Evolution

| Milestone | Phases | Plans | Avg/Plan | Key Change |
|-----------|--------|-------|----------|------------|
| v1.0 | 9 | 19 | ~25 min | Initial build — established all patterns |
| v1.1 | 4 | 5 | ~12 min | Production hardening — TDD + precise plans halved plan time |
| v2.0 | 8 | 13 | ~15 min | Fair value engine + adversarial debate — complex multi-agent architecture |
| v2.1 | 6 | 9 | ~15 min | Domain specialization — opt-in injection pattern, 2 bonus phases delivered |
| v3.0 | 2 | 4 | ~20 min | Observability — full-stack (API+React+MTM+Telegram) in smallest milestone yet |

### Top Lessons (Verified Across Milestones)

1. Milestone audits catch integration gaps that phase-level verification misses
2. Gap closure as lightweight phases (1 plan) is the right granularity for targeted fixes
3. TDD RED-GREEN cycle catches regressions early and enables fearless refactoring (verified v1.0 + v1.1)
4. Thorough research + precise plans eliminate "highest-risk" — v1.1 parallel phase was fastest despite risk flag
5. Opt-in injection with falsy guards is the right pattern for backward-compatible capability extension (v2.1)
6. New requirements should be added to REQUIREMENTS.md at phase creation time, not after implementation
