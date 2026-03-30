---
phase: 02-analysis-pipeline
plan: "01"
subsystem: analysis
tags: [edge-calculation, kelly-sizing, rules-engine, cli, click, sqlalchemy, tdd]

requires:
  - phase: 01-foundation
    provides: RulesConfig dataclass, MarketRow, MarketSnapshotRow, RecommendationRow ORM models, get_session/init_db engine factories

provides:
  - calculate_edge() function (ai_prob/100 - market_price - TAKER_FEE)
  - RulesEngine.evaluate() with all 6 rule types and structured PASS/FAIL result
  - RulesResult dataclass (passed, failures, position_size_usd)
  - Fractional Kelly sizing (_kelly_size) with 0.25x factor, dual cap, min_trade_size guard
  - get_candidates_from_db() standalone helper for pipeline use
  - upsert_recommendations() standalone helper for pipeline use
  - export-candidates CLI command (stdout JSON)
  - import-recommendations CLI command (stdin/file JSON)
  - scout entry point registered in pyproject.toml

affects:
  - 02-analysis-pipeline/02-02 (composite score + whale tracker use RulesEngine)
  - 02-analysis-pipeline/02-03 (pipeline.py imports get_candidates_from_db, upsert_recommendations directly)
  - 03-claude-runner (calls bridge CLI or imports helpers for recommendations)

tech-stack:
  added: [click>=8.0]
  patterns:
    - TDD red-green cycle for pure-math modules
    - Standalone helper functions defined before Click commands (importable without CLI context)
    - Subquery pattern for latest-snapshot-per-market join
    - Upsert-by-condition_id+status to prevent recommendation duplicates

key-files:
  created:
    - scout/analysis/__init__.py
    - scout/analysis/edge.py
    - scout/analysis/rules.py
    - scout/cli/__init__.py
    - scout/cli/bridge.py
    - tests/test_edge.py
    - tests/test_rules.py
    - tests/test_bridge.py
  modified:
    - pyproject.toml

key-decisions:
  - "Kelly formula: f* = (p - q) / (1 - q) with 0.25x fractional factor; capped at min(max_trade_size, max_position_pct * balance)"
  - "LOW confidence always fails rules engine (AI-04 requirement)"
  - "Standalone helpers defined before Click commands so pipeline.py can import them without Click context"
  - "Upsert deduplication keyed on condition_id + status=active to prevent duplicate active recommendations"
  - "datetime.UTC alias used (UP017) for Python 3.11+ compatibility"

patterns-established:
  - "Analysis modules: pure-math functions, no external dependencies, fully unit-testable"
  - "CLI bridge pattern: module-level helpers first, Click commands delegate to them"
  - "All rules evaluated before short-circuit return, so all failures collected in one pass"

requirements-completed: [AI-03, RULES-01, RULES-02, RULES-03, RULES-04]

duration: 15min
completed: 2026-03-28
---

# Phase 02 Plan 01: Analysis Core Summary

**Edge calculation, 6-rule RulesEngine with fractional Kelly sizing, and CLI bridge (export-candidates/import-recommendations) using TDD with 47 passing tests**

## Performance

- **Duration:** ~15 min
- **Started:** 2026-03-28T21:25:00Z
- **Completed:** 2026-03-28T21:40:46Z
- **Tasks:** 2
- **Files modified:** 9

## Accomplishments

- `calculate_edge(ai_pct, market_price)` returns `ai_pct/100 - market_price - 0.002`; 6 unit tests cover positive, negative, and boundary cases
- `RulesEngine.evaluate()` checks all 6 rule types (confidence, edge, liquidity, expiry, open positions, price bounds), collects every failure, then computes 0.25x fractional Kelly position size capped at both `max_trade_size` and `max_position_pct * balance`
- CLI bridge provides standalone `get_candidates_from_db()` and `upsert_recommendations()` importable by pipeline.py, plus Click commands `scout export-candidates` and `scout import-recommendations`

## Task Commits

1. **Task 1: Edge calculation and Rules engine with Kelly sizing** - `c3caf10` (feat)
2. **Task 2: CLI bridge commands (export-candidates, import-recommendations)** - `e404b4b` (feat)

## Files Created/Modified

- `scout/analysis/__init__.py` - Package init
- `scout/analysis/edge.py` - TAKER_FEE constant and calculate_edge() function
- `scout/analysis/rules.py` - RulesResult dataclass, RulesEngine class with Kelly sizing
- `scout/cli/__init__.py` - Package init
- `scout/cli/bridge.py` - get_candidates_from_db(), upsert_recommendations(), CLI commands
- `tests/test_edge.py` - 6 edge calculation tests
- `tests/test_rules.py` - 25 rules engine and Kelly sizing tests
- `tests/test_bridge.py` - 16 bridge integration tests (helpers + CLI via CliRunner)
- `pyproject.toml` - Added click>=8.0 dependency and scout entry point

## Decisions Made

- Kelly formula uses binary Kelly `f* = (p - q) / (1 - q)` where p = AI probability and q = market price, then 0.25x fractional factor applied before balance multiplication and dual cap
- Standalone helper functions are defined at module level before Click commands, ensuring pipeline.py (Plan 02-03) can import them without a Click context
- Upsert deduplication is keyed on `condition_id + status='active'` to prevent multiple active recommendations for the same market
- Used `datetime.UTC` alias (ruff UP017) for Python 3.11+ compatibility

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing Critical] Fixed ruff lint errors (f-string, line length, UP017)**
- **Found during:** Task 2 post-implementation lint check
- **Issue:** 5 lint errors: f-string without placeholder (F541), 2 lines > 100 chars (E501), 2 instances of `datetime.timezone.utc` instead of `datetime.UTC` (UP017)
- **Fix:** Removed extraneous f prefix, split long strings with implicit concatenation, replaced `datetime.timezone.utc` with `datetime.UTC`
- **Files modified:** scout/analysis/rules.py, scout/cli/bridge.py
- **Verification:** `ruff check scout/analysis/ scout/cli/` reports "All checks passed!"
- **Committed in:** e404b4b (Task 2 commit)

---

**Total deviations:** 1 auto-fixed (lint correctness)
**Impact on plan:** Minor style fixes required for ruff compliance. No logic or behavior changes.

## Issues Encountered

None — plan executed as specified with one lint fix applied.

## Next Phase Readiness

- `calculate_edge`, `RulesEngine`, `RulesResult` ready for Plan 02-02 (composite score + whale tracker)
- `get_candidates_from_db()` and `upsert_recommendations()` ready for Plan 02-03 (pipeline orchestrator)
- `scout export-candidates` and `scout import-recommendations` entry points ready for Claude runner integration (Phase 3)
- No blockers

---
*Phase: 02-analysis-pipeline*
*Completed: 2026-03-28*
