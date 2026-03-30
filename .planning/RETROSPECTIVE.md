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

## Cross-Milestone Trends

### Process Evolution

| Milestone | Phases | Plans | Key Change |
|-----------|--------|-------|------------|
| v1.0 | 9 | 19 | Initial build — established all patterns |

### Top Lessons (Verified Across Milestones)

1. Milestone audits catch integration gaps that phase-level verification misses
2. Gap closure as lightweight phases (1 plan) is the right granularity for targeted fixes
