---
phase: 23-domain-profiles
plan: 01
subsystem: analysis
tags: [domain-profiles, llm-prompting, politics, context-engine, debate]

# Dependency graph
requires:
  - phase: 22-domain-registry
    provides: DomainProfile dataclass, _POLITICS_PROFILE with placeholder strings, get_domain_profile registry function
provides:
  - Fully populated _POLITICS_PROFILE with 7 context_focus_areas and concrete bear/bull/calibrator guidance strings
  - SPEC-01/02/03 automated test coverage (21 new tests, 37 total)
affects: [24-context-injection, debate-wiring, pipeline]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Domain guidance strings kept concise for LLM prompt injection (not documentation)"
    - "TDD: wrote tests after content to verify spec compliance rather than before"

key-files:
  created:
    - tests/test_domain_registry.py (new test classes appended)
  modified:
    - scout/domain_registry.py

key-decisions:
  - "_POLITICS_PROFILE guidance strings are self-contained enough to work without prior context — no preamble references needed"
  - "context_focus_areas uses 7 items (polls, fundraising, procedural stage, institutional, comparable elections, opposition signals, timeline risks) — one extra beyond SPEC-01 minimum for completeness"

patterns-established:
  - "Politics domain guidance string style: keyword-dense, imperative framing, 2-4 sentences per field"
  - "Test keyword assertions use .lower() + 'in' operator for resilience to phrasing changes"

requirements-completed: [SPEC-01, SPEC-02, SPEC-03]

# Metrics
duration: 3min
completed: 2026-04-06
---

# Phase 23 Plan 01: Domain Profiles Summary

**Politics domain profile populated with concrete LLM guidance: 7-item context_focus_areas, procedural-friction bear guidance, coalition-strength bull guidance, and procedural-stage-weighted calibrator guidance — all verified by 21 new SPEC tests**

## Performance

- **Duration:** 3 min
- **Started:** 2026-04-06T10:40:11Z
- **Completed:** 2026-04-06T10:43:50Z
- **Tasks:** 2
- **Files modified:** 2

## Accomplishments
- Replaced all four `[placeholder -- Phase 23]` strings in `_POLITICS_PROFILE` with production-ready domain guidance
- `context_focus_areas` now has 7 directives covering polls, fundraising, procedural stage, institutional factors, comparable elections, opposition signals, and timeline risks
- `bear_domain_guidance` covers procedural friction/kill points, opposition signals, and timeline risks
- `bull_domain_guidance` covers coalition strength, procedural momentum, external pressure, and historical base rates
- `calibrator_domain_guidance` addresses procedural stage weighting and election-vs-legislation distinction
- Added 21 new tests (TestPoliticsProfileContent + TestDefaultProfileNeutral) verifying SPEC-01, SPEC-02, SPEC-03
- All 37 domain registry tests pass; full 203-test suite passes

## Task Commits

Each task was committed atomically:

1. **Task 1: Fill politics profile guidance content** - `cf2338f` (feat)
2. **Task 2: Add SPEC-01/02/03 content verification tests** - `9513738` (test)

**Plan metadata:** _(pending docs commit)_

## Files Created/Modified
- `scout/domain_registry.py` - _POLITICS_PROFILE populated with concrete guidance strings (4 fields replaced)
- `tests/test_domain_registry.py` - TestPoliticsProfileContent (14 tests) + TestDefaultProfileNeutral (7 tests) appended

## Decisions Made
- Guidance strings kept at 2-4 sentences each — concise enough for prompt injection, specific enough for domain specialization
- context_focus_areas uses 7 items rather than the SPEC-01 minimum of 5 — opposition signals and timeline risks were natural additions that complete the analytical picture
- TDD flow: tests written after content since Task 1 already satisfied the spec; tests serve as regression guards for Phase 24 wiring

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- `scout/domain_registry.py` is fully populated and ready for Phase 24 context_engine injection
- `context_system_prompt` and `context_focus_areas` are the fields consumed by `generate_context_report` (context_engine)
- `bear_domain_guidance`, `bull_domain_guidance`, `calibrator_domain_guidance` are the fields consumed by debate agents
- No blockers — all guidance strings are production-ready

---
*Phase: 23-domain-profiles*
*Completed: 2026-04-06*
