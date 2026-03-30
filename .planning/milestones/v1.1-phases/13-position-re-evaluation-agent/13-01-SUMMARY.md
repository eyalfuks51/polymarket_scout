---
phase: 13-position-re-evaluation-agent
plan: 01
subsystem: analysis
tags: [sqlite, sqlalchemy, claude, async, tdd, position-management]

# Dependency graph
requires:
  - phase: 10-production-fixes
    provides: PositionRow model, positions table
  - phase: 11-parallel-analysis
    provides: ClaudeRunner async invocation pattern
  - phase: 12-whale-tracker-restoration
    provides: established DB pattern for new tables
provides:
  - PositionReevalRow model (position_reevals table)
  - reeval_position.md prompt template with news search + news_summary field
  - PositionReEvaluator class with evaluate_position() and evaluate_all_open()
  - ReevalResult dataclass
  - REEVAL_JSON_SCHEMA with news_summary extension
affects: [14-daily-reeval-scheduler, notification-agent, dashboard]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "_invoke_reeval() private method returns raw dict (not ClaudeAnalysis) to capture extra JSON fields"
    - "material_change threshold: abs(probability_shift) > 10 percentage points"
    - "SCOUT_REEVAL_MODEL env var for model override, defaults to sonnet"

key-files:
  created:
    - scout/analysis/reeval.py
    - prompts/reeval_position.md
    - tests/test_reeval.py
  modified:
    - scout/db/models.py

key-decisions:
  - "_invoke_reeval() returns raw dict instead of ClaudeAnalysis to capture news_summary field not in ClaudeAnalysis dataclass"
  - "material_change threshold is 10 percentage points (abs shift > 10)"
  - "SCOUT_REEVAL_MODEL env var controls model, defaults to sonnet (re-eval is Sonnet-tier task)"
  - "evaluate_position() fetches most recent recommendation (order_by created_at DESC) for original probability"

patterns-established:
  - "Re-eval pattern: query market + recommendation -> render prompt -> invoke -> persist row -> return dataclass"
  - "Extra JSON fields beyond ClaudeAnalysis: use private _invoke_reeval() that returns raw dict"

requirements-completed: [INTL-01, INTL-03]

# Metrics
duration: 18min
completed: 2026-03-30
---

# Phase 13 Plan 01: Position Re-Evaluation Agent Core Summary

**PositionReevalRow DB model + Claude-powered PositionReEvaluator class that queries open positions, re-evaluates against fresh news, and persists probability_shift and material_change flag to SQLite**

## Performance

- **Duration:** 18 min
- **Started:** 2026-03-30T13:16:22Z
- **Completed:** 2026-03-30T13:34:00Z
- **Tasks:** 2 (each TDD: RED + GREEN)
- **Files modified:** 4

## Accomplishments
- PositionReevalRow model added to scout/db/models.py with all 9 required columns and FK to markets
- reeval_position.md prompt template with CONSTRAINTS (de-anchoring), INSTRUCTIONS (news search), original context vars, and news_summary JSON output field
- PositionReEvaluator class with evaluate_position(), evaluate_all_open(), and private _invoke_reeval() returning raw dict
- Full TDD: 11 tests covering model columns/FK, probability_shift computation, material_change flag (> 10pp), None handling (no crash), news_summary storage, and evaluate_all_open() iteration

## Task Commits

Each task was committed atomically:

1. **TDD RED - Model + Evaluator tests** - `d3057ac` (test)
2. **Task 1: PositionReevalRow model + prompt template** - `af6f92a` (feat)
3. **Task 2: PositionReEvaluator class** - `8261e1a` (feat)

**Plan metadata:** (docs commit — see below)

_Note: TDD tasks use RED (test) + GREEN (feat) commits per task._

## Files Created/Modified
- `scout/db/models.py` - Added PositionReevalRow model (position_reevals table)
- `prompts/reeval_position.md` - Re-evaluation prompt with original context + news_summary output
- `scout/analysis/reeval.py` - PositionReEvaluator class, ReevalResult dataclass, REEVAL_JSON_SCHEMA
- `tests/test_reeval.py` - 11 unit tests covering model and evaluator behavior

## Decisions Made
- **_invoke_reeval() returns raw dict**: ClaudeAnalysis dataclass doesn't have news_summary. Instead of hacking the dataclass or using a delimiter in reasoning, a private method returns the full parsed dict so all fields are accessible before constructing the result.
- **material_change threshold = 10pp**: abs(probability_shift) > 10 matches plan spec; edge case at exactly 10 is False (not material).
- **SCOUT_REEVAL_MODEL defaults to "sonnet"**: Re-evaluation is a Sonnet-tier task (web search + structured output), not requiring Opus depth.
- **Most recent recommendation used**: evaluate_position() fetches RecommendationRow ordered by created_at DESC to get the latest original probability.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- PositionReEvaluator is ready to be wired into a scheduler (daily cron or CLI command)
- evaluate_all_open() is the primary entry point for a daily re-evaluation job
- Re-eval results in position_reevals are ready for notification dispatch (material_change flag)
- SCOUT_REEVAL_MODEL env var available for model override

---
*Phase: 13-position-re-evaluation-agent*
*Completed: 2026-03-30*
