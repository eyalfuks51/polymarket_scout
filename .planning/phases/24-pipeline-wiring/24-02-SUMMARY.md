---
phase: 24-pipeline-wiring
plan: 02
subsystem: pipeline
tags: [domain-profiles, pipeline-wiring, tdd, analyze_market]

dependency_graph:
  requires:
    - phase: 24-01
      provides: generate_context_report(domain_profile=None) and run_debate(domain_profile=None) injection hooks
    - phase: 22-domain-registry
      provides: get_domain_profile(slug) registry function and DomainProfile dataclass
    - phase: 23-domain-profiles
      provides: _POLITICS_PROFILE with concrete guidance strings
  provides:
    - analyze_market auto-resolves DomainProfile from market.category and passes it to all LLM stages
  affects:
    - 25-end-to-end-smoke-test (will verify full politics domain flow end-to-end)

tech-stack:
  added: []
  patterns:
    - Domain profile auto-resolution at pipeline entry point (analyze_market resolves, callers never touch registry)
    - get_domain_profile(market.category or "") — falsy guard handles None category safely
    - TDD RED → GREEN cycle

key-files:
  created: []
  modified:
    - scout/pipeline.py
    - tests/test_pipeline_v2.py

key-decisions:
  - "Domain profile resolved in analyze_market after filter pass — profile is auto-resolved, callers never need to know the registry exists"
  - "market.category or '' pattern: None category routes to default profile (empty strings), identical to no-profile behavior"
  - "scan_markets not updated — it calls analyze_market internally for single-market paths; batch scan does not need domain_profile wiring in this phase"
  - "Test slug correction: plan specified 'electoral-politics' which is not in POLITICS_CATEGORIES; fixed to 'elections' which IS registered"

patterns-established:
  - "Pipeline entry point pattern: resolve domain profile immediately after filter pass, pass through all LLM stages"

requirements-completed: [WIRE-03]

duration: 8min
completed: 2026-04-06
---

# Phase 24 Plan 02: Pipeline Domain Profile Wiring Summary

**analyze_market auto-resolves DomainProfile from market.category via get_domain_profile and passes it through to generate_context_report and run_debate — completing the WIRE-03 pipeline connector.**

## Performance

- **Duration:** ~8 min
- **Started:** 2026-04-06T15:16:56Z
- **Completed:** 2026-04-06T15:24:29Z
- **Tasks:** 2
- **Files modified:** 2

## Accomplishments

- Added `from scout.domain_registry import get_domain_profile` import to pipeline.py
- Inserted domain profile lookup stage after filter pass: `profile = get_domain_profile(market.category or "")`
- Passed `domain_profile=profile` to `generate_context_report` (Stage 4) and `run_debate` (Stage 6)
- Added `TestDomainProfileWiring` class with 5 tests: politics slug, unknown slug, None category, debate passthrough, filter-fail short-circuit
- Full regression: 87 tests pass across test_pipeline_v2.py + test_debate.py; no new failures introduced

## Task Commits

Each task was committed atomically:

1. **Task 1 RED: Add failing TestDomainProfileWiring tests** - `3d35cb0` (test)
2. **Task 1 GREEN: Wire domain profile lookup and passthrough in analyze_market** - `20d2424` (feat)
3. **Task 2: Full suite regression check** - (verification only, no code changes)

## Files Created/Modified

- `scout/pipeline.py` - Added get_domain_profile import; domain profile lookup stage; domain_profile kwarg in generate_context_report and run_debate calls
- `tests/test_pipeline_v2.py` - Added TestDomainProfileWiring class with 5 integration tests

## Decisions Made

- Domain profile resolved in analyze_market immediately after filter pass — callers never need to know the registry exists
- `market.category or ""` pattern: None category produces empty string, routes to default profile (empty strings), behaviorally identical to no-profile
- scan_markets not updated — the batch scan path does not call analyze_market for individual markets in this phase; domain profile wiring is scoped to analyze_market only per plan spec

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed test slug: 'electoral-politics' not in POLITICS_CATEGORIES**
- **Found during:** Task 1 GREEN (running tests after implementation)
- **Issue:** Plan specified `category="electoral-politics"` in test fixtures but that slug is not registered in POLITICS_CATEGORIES / _REGISTRY — get_domain_profile returns default profile, not politics profile, causing assertion failures
- **Fix:** Changed test fixtures to use `"elections"` which IS in POLITICS_CATEGORIES and maps to _POLITICS_PROFILE
- **Files modified:** tests/test_pipeline_v2.py
- **Verification:** All 5 new tests pass with correct assertions
- **Committed in:** 20d2424 (Task 1 GREEN commit)

---

**Total deviations:** 1 auto-fixed (Rule 1 - bug in test data)
**Impact on plan:** Necessary correction — test intent was correct (use a registered politics slug), slug value was wrong. No scope creep.

## Issues Encountered

- pytest collect-all error (I/O operation on closed file) when running all test files together — pre-existing infrastructure issue; mitigated by running files individually. All results confirmed passing.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- WIRE-01, WIRE-02, WIRE-03 all complete: domain profiles flow from market.category through registry lookup into both LLM stages
- Phase 25 smoke test can now verify end-to-end politics domain specialization with a live market

---
*Phase: 24-pipeline-wiring*
*Completed: 2026-04-06*
