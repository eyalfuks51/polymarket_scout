---
phase: 36-migrate-context-engine-to-gemini-flash-grounding
plan: 02
subsystem: database
tags: [gemini, context-engine, settings, orm, sqlite, migration]

# Dependency graph
requires:
  - phase: 35-migrate-news-subsystem-to-gemini-flash-lite
    provides: scout_news_llm pattern in Settings + llm_provider tracking pattern

provides:
  - Settings.scout_context_llm field reading SCOUT_CONTEXT_LLM env var
  - ContextReport.llm_provider field with default 'claude'
  - PaperTradeLogRow.context_llm_provider nullable TEXT column
  - scripts/migrate_add_context_llm_provider.py idempotent migration

affects:
  - 36-03-PLAN (context_engine dispatch wires SCOUT_CONTEXT_LLM to Gemini/Claude path)

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Provider field-with-default pattern: add llm_provider as LAST field of dataclass with default='claude' so all existing callers unaffected"
    - "Idempotent SQLite migration via duplicate column name catch"

key-files:
  created:
    - scripts/migrate_add_context_llm_provider.py
  modified:
    - scout/config.py
    - scout/context_engine.py
    - scout/db/models.py

key-decisions:
  - "ContextReport.llm_provider added as last field with default='claude' — all existing 6-arg instantiation sites unchanged"
  - "Migration uses raw sqlite3 (not SQLAlchemy Inspector) consistent with plan spec and simpler for single-column migration"

patterns-established:
  - "Schema-first approach: lay field/column foundation in Plan 02 before wiring dispatch in Plan 03"

requirements-completed: [CTX-GEMINI-02]

# Metrics
duration: 8min
completed: 2026-04-11
---

# Phase 36 Plan 02: Context Engine Schema Foundation Summary

**Settings.scout_context_llm + ContextReport.llm_provider field + PaperTradeLogRow.context_llm_provider column — schema foundation for Gemini dispatch with zero behavioral changes**

## Performance

- **Duration:** 8 min
- **Started:** 2026-04-11T00:00:00Z
- **Completed:** 2026-04-11T00:08:00Z
- **Tasks:** 2
- **Files modified:** 4

## Accomplishments
- `Settings.scout_context_llm` reads `SCOUT_CONTEXT_LLM` env var, defaults to `"claude"` — mirrors existing `scout_news_llm` pattern from Phase 35
- `ContextReport.llm_provider` added as 7th field with default `"claude"` — all existing `ContextReport(...)` instantiation sites work unchanged
- `PaperTradeLogRow.context_llm_provider` nullable TEXT column added to ORM model and live database
- Idempotent migration script handles both first-run and re-run gracefully

## Task Commits

Each task was committed atomically:

1. **Task 1: Add scout_context_llm to Settings and llm_provider to ContextReport** - `b632a5c` (feat)
2. **Task 2: Add context_llm_provider to ORM model and write migration script** - `39664d5` (feat)

**Plan metadata:** (docs commit — pending)

## Files Created/Modified
- `scout/config.py` - Added `scout_context_llm` field after `scout_news_llm`
- `scout/context_engine.py` - Added `llm_provider: str = "claude"` as last field of `ContextReport`
- `scout/db/models.py` - Added `context_llm_provider: Mapped[str | None]` column to `PaperTradeLogRow`
- `scripts/migrate_add_context_llm_provider.py` - New idempotent SQLite migration script

## Decisions Made
- `ContextReport.llm_provider` placed as LAST field with default so no existing call sites need updating — same pattern as `llm_provider` in Phase 35's `NewsCheckResult`
- Migration uses raw `sqlite3` (not SQLAlchemy Inspector) per plan spec — simpler for a single-column nullable addition

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
None.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- Schema foundation complete: Plan 03 can read `Settings().scout_context_llm` to dispatch to Gemini or Claude
- `ContextReport.llm_provider` field ready to be populated by Plan 03 dispatch logic
- `context_llm_provider` column in DB ready to be persisted by paper_trader.py in Plan 03

---
*Phase: 36-migrate-context-engine-to-gemini-flash-grounding*
*Completed: 2026-04-11*
