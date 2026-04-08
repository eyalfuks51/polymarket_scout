---
gsd_state_version: 1.0
milestone: v3.1
milestone_name: News Velocity Engine
status: executing
stopped_at: Completed 32-02-PLAN.md — HourlyCostBudget cost cap + _run_news_cycle_async budget enforcement
last_updated: "2026-04-08T16:22:03.157Z"
last_activity: "2026-04-08 — Plan 30-01 complete: NewsCheckResult + news-check CLI command"
progress:
  total_phases: 12
  completed_phases: 11
  total_plans: 16
  completed_plans: 16
  percent: 25
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-04-08)

**Core value:** Generate alpha on Polymarket via calibrated fair value estimates from adversarial debate, with strict structural filters and disciplined sizing.
**Current focus:** Phase 30 of 33 — News Check Engine

## Current Position

Phase: 30 of 33 (News Check Engine)
Plan: 01 complete, ready for Plan 02 (if exists) or Phase 31
Status: In progress
Last activity: 2026-04-08 — Plan 30-01 complete: NewsCheckResult + news-check CLI command

Progress: [██░░░░░░░░] 25%

## Performance Metrics

**Velocity:**
- Total plans completed: 1 (v3.1)
- Average duration: 25 min
- Total execution time: 25 min

**By Phase:**

| Phase | Plans | Total | Avg/Plan |
|-------|-------|-------|----------|
| 30-news-check-engine | 1 | 25 min | 25 min |

*Updated after each plan completion*
| Phase 31-news-action-engine P01 | 15 | 2 tasks | 2 files |
| Phase 31-news-action-engine P02 | 18 | 2 tasks | 5 files |
| Phase 32-news-velocity-scheduler P01 | 12 | 2 tasks | 2 files |
| Phase 32-news-velocity-scheduler P02 | 8 | 2 tasks | 2 files |

## Accumulated Context

### Decisions

- [Phase 30-01]: Materiality threshold (>5pp) enforced in _parse_response, overriding LLM's is_material field for consistency
- [Phase 30-01]: check_all_open_trades catches per-trade exceptions and appends failure sentinel NewsCheckResult to preserve full batch output
- [v2.1]: DomainProfile registry auto-injects into analyze_market; scan_markets injection deferred to v3.x
- [Phase 26]: spread=None is fail-closed — no CLOB data rejects the market (execution integrity)
- [Phase 28-paper-trade-dashboard]: PaperTradesPanel uses two separate React Query hooks: unfiltered stats query for KPIs/domain/scatter, filtered trades query for trade table
- [Phase 29-v2-0-portfolio-management]: MTM unrealized P&L: shares=stake/entry, unrealized=(midpoint-entry)*shares for YES (negated for NO)
- [Phase 29-v2-0-portfolio-management]: paper-digest makes no network calls — pure SQLite read; paper-mtm handles all live price fetching
- [v3.1 roadmap]: Phase 31 split from scheduler — News Action Engine (HOLD/ADD/EXIT) is its own phase before the scheduler. Bear/Bull mini-debate (no Calibrator) for speed. Early-exit P&L tracked separately from hold-to-resolution.
- [Phase 31-01]: _compute_action uses strict >5pp threshold (5.0pp itself returns HOLD, 5.1pp returns ADD/EXIT)
- [Phase 31-01]: Bear/Bull agents use Sonnet mini-debate (no Calibrator); synthesis is arithmetic average of two probability estimates
- [Phase 31-02]: Migration uses SQLAlchemy Inspector (sa_inspect) consistent with existing migrations, not raw sqlite3 conn
- [Phase 31-02]: send_news_action_alert uses getattr duck-typing on result object to avoid circular import of ReEvalResult
- [Phase 32-01]: run_daemon fires _run_news_cycle immediately on startup before APScheduler 15-min interval — no cold-start delay
- [Phase 32-01]: Trading-hours guard is 08:00 inclusive, 22:00 exclusive — daemon stays alive but skips job body outside window
- [Phase 32-02]: BudgetExhausted breaks per-trade loop in _run_news_cycle_async — per-trade iteration enables mid-loop abort; charge(1) before news check and charge(2) before reeval guarantees no partial Telegram alerts
- [Phase 32-02]: _budget is module-level singleton (not per-cycle) — correctly accumulates calls across multiple 15-min APScheduler firings within same hour

### Pending Todos

None.

### Blockers/Concerns

- Pre-existing test failures: test_rules.py, test_pipeline.py, test_bridge.py, test_context_engine.py (not blocking)
- scan_markets domain_profile injection deferred from v2.1 (tech debt carry-forward)

## Session Continuity

Last session: 2026-04-08T16:19:15.169Z
Stopped at: Completed 32-02-PLAN.md — HourlyCostBudget cost cap + _run_news_cycle_async budget enforcement
Resume file: None
Next action: `/gsd:plan-phase 31` (News Action Engine — HOLD/ADD/EXIT decisions using NewsCheckResult)
