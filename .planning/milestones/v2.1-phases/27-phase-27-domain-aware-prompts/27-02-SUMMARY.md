---
phase: 27-phase-27-domain-aware-prompts
plan: 02
subsystem: cli
tags: [rich, domain-registry, scan, bridge, console-output]

# Dependency graph
requires:
  - phase: 27-phase-27-domain-aware-prompts
    provides: "Phase 27-01: enriched politics domain profile guidance strings"
  - phase: 22-domain-registry
    provides: "get_domain_profile() and DomainProfile with display_name and name fields"
  - phase: 19-pipeline-integration
    provides: "scan_markets() returning list[AnalysisReport] with fv_result, debate_result, filter_result"
provides:
  - "_build_domain_breakdown() helper function in bridge.py — importable standalone"
  - "Per-domain breakdown Rich table printed after main scan table in scout scan"
affects: [bridge.py, scan-output, operator-visibility]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Post-scan additive display: breakdown table inserted after existing summary, never replacing it"
    - "lazy import of domain_registry inside helper function to avoid circular import risk"
    - "analyzed_count guard: breakdown skipped when no FV results (phase1_only mode)"
    - "try/except BLE001 wraps entire breakdown render — scan never crashes on display errors"

key-files:
  created: []
  modified:
    - scout/cli/bridge.py

key-decisions:
  - "analyzed_count > 0 guard: breakdown only prints when at least one market was fully analyzed (FV computed); phase1_only scans produce no breakdown"
  - "domain_label fallback: unknown({category or no category}) when DomainProfile.name == default — clear label instead of empty string"
  - "BUY signals color: green when > 0, dim when 0 — visual attention on actionable rows"
  - "Avg Edge in pp (e.g. 12.3pp) when edges exist, em-dash otherwise — consistent with existing edge display convention"

patterns-established:
  - "Additive display pattern: new table appended below existing summary, existing summary line unchanged"
  - "Defensive render pattern: try/except around any new Rich table; logs warning, never breaks scan"

requirements-completed: [DAP-02]

# Metrics
duration: 8min
completed: 2026-04-07
---

# Phase 27 Plan 02: Domain-Aware Prompts — Scan Breakdown Summary

**Per-domain breakdown Rich table added to `scout scan` output showing analyzed, debated, BUY signal counts and avg edge per domain category**

## Performance

- **Duration:** ~8 min
- **Started:** 2026-04-07T10:20:00Z
- **Completed:** 2026-04-07T10:28:00Z
- **Tasks:** 1
- **Files modified:** 1

## Accomplishments
- Added `_build_domain_breakdown(reports)` helper to `bridge.py` — directly importable and testable in isolation
- Inserted breakdown render in `_scan_v2_async` after the existing scan summary line, before `if dry_run:` block
- BUY signals highlighted green (> 0) or dim (0); avg edge shown in `pp` format matching existing edge display convention
- Failed-filter markets excluded from breakdown; unknown slugs labeled `unknown (slug or no category)` rather than crashing
- Entire feature guarded by `analyzed_count > 0` (skips phase1_only/filter-only scans) and wrapped in `try/except` (display error never breaks scan)

## Task Commits

1. **Task 1: Add _build_domain_breakdown helper and render it in _scan_v2_async** - `3aa080a` (feat)

**Plan metadata:** _(to be added by final commit)_

## Files Created/Modified
- `scout/cli/bridge.py` - Added `_build_domain_breakdown()` helper (lines ~412-476) + render call in `_scan_v2_async` tail

## Decisions Made
- `analyzed_count > 0` guard: breakdown only prints when at least one market was fully analyzed (fv_result is not None); phase1_only scans that only run filters produce no FV results and no breakdown table
- `domain_label` fallback: when `profile.name == "default"` (unknown category slug), label shown as `unknown (slug or no category)` — informative rather than empty string or crash
- BUY signal coloring: green when > 0, dim when 0 — draws operator attention to actionable rows
- Avg Edge as `pp` string (e.g. `12.3pp`) or `—` — consistent with existing edge display throughout bridge.py

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
- `pytest` teardown produces a Windows I/O error (`ValueError: I/O operation on closed file`) due to pre-existing Python 3.13 + pytest interaction on Windows stdout. This is a known pre-existing issue (documented in STATE.md blockers) unrelated to these changes. Primary verification via direct Python script confirmed the helper function works correctly.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- Phase 27 complete: both plan 01 (enriched politics domain profile guidance) and plan 02 (scan breakdown table) delivered
- Operators can now see per-domain alpha distribution at a glance after each scan run
- No blockers for next milestone work

---
*Phase: 27-phase-27-domain-aware-prompts*
*Completed: 2026-04-07*

## Self-Check: PASSED

- FOUND: `scout/cli/bridge.py`
- FOUND: `.planning/phases/27-phase-27-domain-aware-prompts/27-02-SUMMARY.md`
- FOUND: commit `3aa080a` (feat(27-02): add _build_domain_breakdown helper and render in _scan_v2_async)
- FOUND: commit `575735d` (docs(27-02): complete domain breakdown scan table plan)
