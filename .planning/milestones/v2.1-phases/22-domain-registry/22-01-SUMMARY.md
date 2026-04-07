---
phase: 22-domain-registry
plan: 01
subsystem: domain
tags: [dataclass, registry, politics, filters, slug-lookup]

# Dependency graph
requires:
  - phase: quick-7
    provides: "POLITICS_CATEGORIES 106+ slug whitelist in scout/filters.py"
provides:
  - "DomainProfile 9-field @dataclass (DOM-01)"
  - "get_domain_profile(slug) registry function with fallback (DOM-02)"
  - "Exhaustive politics slug coverage via _REGISTRY dict comprehension (DOM-03)"
  - "scout/domain_registry.py as stable contract for Phases 23 and 24"
affects: [23-domain-profiles, 24-pipeline-wiring]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Registry pattern: _REGISTRY dict built from profile's own category_slugs (single source of truth)"
    - "Graceful fallback: _REGISTRY.get(slug, _DEFAULT_PROFILE) -- never raises"
    - "Phase-forward stubs: placeholder strings mark Phase 23 fill points clearly"

key-files:
  created:
    - scout/domain_registry.py
    - tests/test_domain_registry.py
  modified: []

key-decisions:
  - "DomainProfile is @dataclass (not Pydantic) per project convention; 9 fields locked in DOM-01"
  - "_REGISTRY dict built from _POLITICS_PROFILE.category_slugs which IS POLITICS_CATEGORIES -- single source of truth, stays in sync automatically"
  - "Phase 23 fills concrete guidance strings; this phase delivers only typed contract and registry plumbing"

patterns-established:
  - "Domain profile stubs: use '[placeholder -- Phase N]' in string fields to signal where future phases inject content"
  - "Registry exhaustiveness: verify via dict comprehension over profile's own category_slugs (no manual duplication)"

requirements-completed: [DOM-01, DOM-02, DOM-03]

# Metrics
duration: 12min
completed: 2026-04-06
---

# Phase 22 Plan 01: Domain Registry Summary

**DomainProfile 9-field @dataclass + get_domain_profile() slug registry wiring all 112 POLITICS_CATEGORIES slugs to a politics profile with automatic sync via single import**

## Performance

- **Duration:** ~12 min
- **Started:** 2026-04-06T00:00:00Z
- **Completed:** 2026-04-06T00:12:00Z
- **Tasks:** 2 (both TDD)
- **Files modified:** 2

## Accomplishments
- DomainProfile dataclass with all 9 required fields established as stable typed contract for Phases 23/24
- get_domain_profile() registry with dict.get fallback -- never raises on unknown slugs
- _REGISTRY built from _POLITICS_PROFILE.category_slugs (which equals POLITICS_CATEGORIES) -- no slug duplication, automatic sync with filters.py
- 16 unit tests passing across 3 test classes: DOM-01 (contract), DOM-02 (lookup/fallback), DOM-03 (exhaustive slug coverage)

## Task Commits

Each task was committed atomically:

1. **Task 1 RED** - `7020777` (test: failing import test driving TDD)
2. **Task 1 GREEN** - `ade52e9` (feat: DomainProfile dataclass + get_domain_profile registry)
3. **Task 2** - `4b81caf` (test: 16 unit tests for DOM-01, DOM-02, DOM-03)
4. **Cleanup** - `2fa0a78` (chore: remove temporary TDD RED scaffolding test)

**Plan metadata:** (docs commit below)

_Note: TDD tasks have multiple commits (test RED -> feat GREEN)_

## Files Created/Modified
- `scout/domain_registry.py` - DomainProfile @dataclass + _POLITICS_PROFILE + _DEFAULT_PROFILE + _REGISTRY dict + get_domain_profile() function
- `tests/test_domain_registry.py` - 16 tests across TestDomainProfileContract, TestGetDomainProfileLookup, TestPoliticsSlugsExhaustive

## Decisions Made
- POLITICS_CATEGORIES currently has 112 slugs (plan mentioned 106 from an earlier count; registry covers all 112 exhaustively)
- No new dependencies added -- dataclasses is stdlib, import from scout.filters is already a project module

## Deviations from Plan

None - plan executed exactly as written. The slug count discrepancy (112 vs 106 mentioned in plan) reflects prior quick-task additions to POLITICS_CATEGORIES; the registry handles the actual current set correctly via the import.

## Issues Encountered
- `py -m pytest tests/ -x -q` with multiple test files hits a pre-existing "ValueError: I/O operation on closed file" in pytest capture (asyncio subprocess tests). Unrelated to domain registry. Verified by running test_domain_registry.py in isolation: 16/16 passed. Also ran tests/test_filters.py, test_fair_value.py, test_base_rates.py, test_paper_trader.py in combination: 161 passed.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- scout/domain_registry.py is stable and importable; DomainProfile contract locked
- Phase 23 can now fill `context_system_prompt`, `context_focus_areas`, `bear/bull/calibrator_domain_guidance` with real content for the politics profile
- Phase 24 wires get_domain_profile() into the pipeline at the context_engine and debate call sites
- No blockers

---
*Phase: 22-domain-registry*
*Completed: 2026-04-06*
