---
gsd_state_version: 1.0
milestone: v3.2
milestone_name: Lagging Indicators & Performance Attribution
status: executing
stopped_at: Completed 36-04-PLAN.md — integration tests + ARCHITECTURE.md multi-provider table
last_updated: "2026-04-10T21:17:06.789Z"
last_activity: "2026-04-08 — Plan 30-01 complete: NewsCheckResult + news-check CLI command"
progress:
  total_phases: 18
  completed_phases: 14
  total_plans: 24
  completed_plans: 24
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
| Phase 34-whale-signal-integration P01 | 20 | 2 tasks | 4 files |
| Phase 34-whale-signal-integration P02 | 20 | 3 tasks | 4 files |
| Phase 35-migrate-news-subsystem-to-gemini-flash-lite P01 | 18 | 2 tasks | 4 files |
| Phase 36 P02 | 8 | 2 tasks | 4 files |
| Phase 36-migrate-context-engine-to-gemini-flash-grounding P01 | 8 | 1 tasks | 1 files |
| Phase 36-migrate-context-engine-to-gemini-flash-grounding P03 | 8 | 2 tasks | 2 files |
| Phase 36-migrate-context-engine-to-gemini-flash-grounding P04 | 10 | 1 tasks | 1 files |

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
- [Phase 34-01]: WhaleSignalResult is a separate dataclass from WhaleSignal — adds lookback_hours field and is the public contract for the news pipeline (not tied to DB persistence)
- [Phase 34-01]: Zero-signal fallback on httpx.HTTPError + broad Exception: news cycle must never fail due to whale API outage
- [Phase 34-01]: TYPE_CHECKING guard for WhaleSignalResult in news_reeval.py prevents circular import at runtime; no Sonnet budget charge for whale httpx call
- [Phase 34-02]: asyncio.run() inside sync FastAPI route for whale fan-out — consistent with existing scan pipeline pattern
- [Phase 34-02]: Whale badge shows direction + dominant count only when aligned=true — unaligned signals show direction only, reduces noise
- [Phase 35-01]: Used google-genai>=1.0 (new unified SDK) instead of deprecated google-generativeai; new SDK uses Client pattern: genai.Client(api_key=...).models.generate_content()
- [Phase 35-01]: call_gemini_json reads get_settings() inside function body (not at import time) to avoid circular import between scout.llm and scout.config
- [Phase 35-01]: JSON parse failure sets parsed_json=None but success=True — raw text still available to caller; retry triggers are 429/503/network/ConnectionError/TimeoutError only
- [Phase 35-02]: SCOUT_NEWS_LLM=claude (default): zero code path changes — _call_claude_cli() identical to old _call_api()
- [Phase 35-02]: _call_gemini() returns raw text string so _parse_response() works identically for both providers
- [Phase 35-02]: Sentinel NewsCheckResult in check_all_open_trades() gets llm_provider='unknown' to distinguish from normal failures
- [Phase Phase 36-02]: ContextReport.llm_provider added as last field with default='claude' — all existing 6-arg instantiation sites unchanged
- [Phase Phase 36-02]: Migration uses raw sqlite3 (not SQLAlchemy Inspector) consistent with plan spec — simpler for single-column nullable addition
- [Phase 36-01]: response_mime_type='application/json' incompatible with google_search tool (API 400) — removed from grounded config; JSON extracted via json.loads() + regex fallback
- [Phase 36-01]: grounding_sources may be empty list when model uses Search internally — valid API behavior, not a bug
- [Phase 36-03]: _build_context_prompt() extracts shared prompt builder — byte-identical prompts for Claude and Gemini paths
- [Phase 36-03]: Gemini sanity range [-0.15, +0.15] wider than output clamp range — catches truly anomalous responses before _parse_response applies final clamping
- [Phase 36-03]: Fallback provider string 'gemini-flash->claude-fallback' distinguishes from pure Claude runs in paper_trade_logs
- [Phase 36-04]: ARCHITECTURE.md multi-provider table updated: context_engine row added with SCOUT_CONTEXT_LLM, gemini-2.5-flash, grounding note
- [Phase 36-04]: Production activation is manual: add SCOUT_CONTEXT_LLM=gemini-flash to Task Scheduler env, no code deploy

### Pending Todos

None.

### Roadmap Evolution

- Phase 34 added: Whale Signal Integration
- Phase 35 added: Migrate news subsystem to Gemini Flash-Lite
- Phase 36 added: Migrate context_engine to Gemini 2.5 Flash with Grounding

### Blockers/Concerns

- Pre-existing test failures: test_rules.py, test_pipeline.py, test_bridge.py, test_context_engine.py (not blocking)
- scan_markets domain_profile injection deferred from v2.1 (tech debt carry-forward)

## Session Continuity

Last session: 2026-04-10T21:17:06.782Z
Stopped at: Completed 36-04-PLAN.md — integration tests + ARCHITECTURE.md multi-provider table
Resume file: None
Next action: `/gsd:plan-phase 31` (News Action Engine — HOLD/ADD/EXIT decisions using NewsCheckResult)
