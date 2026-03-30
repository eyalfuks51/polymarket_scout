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

## Cross-Milestone Trends

### Process Evolution

| Milestone | Phases | Plans | Avg/Plan | Key Change |
|-----------|--------|-------|----------|------------|
| v1.0 | 9 | 19 | ~25 min | Initial build — established all patterns |
| v1.1 | 4 | 5 | ~12 min | Production hardening — TDD + precise plans halved plan time |

### Top Lessons (Verified Across Milestones)

1. Milestone audits catch integration gaps that phase-level verification misses
2. Gap closure as lightweight phases (1 plan) is the right granularity for targeted fixes
3. TDD RED-GREEN cycle catches regressions early and enables fearless refactoring (verified v1.0 + v1.1)
4. Thorough research + precise plans eliminate "highest-risk" — v1.1 parallel phase was fastest despite risk flag
