---
gsd_state_version: 1.0
milestone: v3.1
milestone_name: News Velocity Engine
status: defining_requirements
stopped_at: Milestone v3.1 started
last_updated: "2026-04-08T15:58:00.000Z"
last_activity: 2026-04-08 — Milestone v3.1 started
progress:
  total_phases: 0
  completed_phases: 0
  total_plans: 0
  completed_plans: 0
  percent: 0
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-04-08)

**Core value:** Generate alpha on Polymarket via calibrated fair value estimates from adversarial debate, with strict structural filters and disciplined sizing.
**Current focus:** Defining requirements for v3.1 News Velocity Engine

## Current Position

Phase: Not started (defining requirements)
Plan: —
Status: Defining requirements
Last activity: 2026-04-08 — Milestone v3.1 started

Progress: [░░░░░░░░░░] 0%

## Accumulated Context

### Decisions

- [v2.1]: DomainProfile registry auto-injects into analyze_market; scan_markets injection deferred to v3.x
- [Phase 26]: spread=None is fail-closed — no CLOB data rejects the market (execution integrity)
- [Phase 27]: domain_label fallback: unknown(slug) when DomainProfile.name == default — no crash
- [Phase 28-paper-trade-dashboard]: Migration runs in get_session() with process-level guard to avoid per-request overhead for domain_label column
- [Phase 28-paper-trade-dashboard]: PaperTradeOut.status computed in helper function (not DB column), constructed manually to avoid model_config complexity
- [Phase 28-paper-trade-dashboard]: PaperTradesPanel uses two separate React Query hooks: unfiltered stats query for KPIs/domain/scatter, filtered trades query for trade table
- [Phase 29-v2-0-portfolio-management]: MTM unrealized P&L: shares=stake/entry, unrealized=(midpoint-entry)*shares for YES (negated for NO)
- [Phase 29-v2-0-portfolio-management]: run_mtm() per-trade try/except skips individual Gamma/CLOB failures to maximize coverage per run
- [Phase 29-v2-0-portfolio-management]: ROI in portfolio digest = realized_pnl / 1000.0 (v2.0 paper trading BANKROLL constant)
- [Phase 29-v2-0-portfolio-management]: paper-digest makes no network calls — pure SQLite read; paper-mtm handles all live price fetching

### Pending Todos

None.

### Blockers/Concerns

- DASH-01: current_price/unrealized_pnl in DB but not in PaperTradeOut API response — targeted in v3.1
- Pre-existing test failures: test_rules.py, test_pipeline.py, test_bridge.py, test_context_engine.py (not blocking)
- scan_markets domain_profile injection deferred from v2.1 (tech debt carry-forward)

## Session Continuity

Last session: 2026-04-08
Stopped at: Milestone v3.1 started, defining requirements
Resume file: None
Next action: `/gsd:plan-phase 30`
