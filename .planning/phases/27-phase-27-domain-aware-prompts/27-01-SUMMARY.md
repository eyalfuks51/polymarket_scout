---
phase: 27-phase-27-domain-aware-prompts
plan: 01
subsystem: domain
tags: [domain-registry, cli, prompt-engineering, politics, polymarket]

# Dependency graph
requires:
  - phase: 23-domain-profiles
    provides: "_POLITICS_PROFILE stub guidance strings in domain_registry.py"
  - phase: 22-domain-registry
    provides: "DomainProfile dataclass, get_domain_profile(), _REGISTRY lookup"
  - phase: 24-pipeline-wiring
    provides: "domain profile injection into context_engine and debate agents"
provides:
  - "Expert-level _POLITICS_PROFILE guidance with quantified political domain knowledge (filibuster=60 votes, discharge petition=218 signatures, stage-specific base rates)"
  - "scout domain show <name> CLI command for prompt injection inspection"
affects: [context_engine, debate_engine, future-domain-profiles, prompt-quality]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Lazy imports inside CLI command body (no module-level imports in bridge.py)"
    - "Secondary name-prefix lookup in show_domain: slug lookup first, then profile.name-in-name fallback"

key-files:
  created: []
  modified:
    - scout/domain_registry.py
    - scout/cli/bridge.py

key-decisions:
  - "[Phase 27-01]: _POLITICS_PROFILE guidance strings enriched with stage-specific base rates: most bills die in committee; cloture passage >80%; polling RMSE ~3pp within 2 weeks"
  - "[Phase 27-01]: show_domain secondary lookup checks registered_profile.name in name (e.g. 'politics' in 'electoral-politics') to handle Polymarket category slug variants not in POLITICS_CATEGORIES"
  - "[Phase 27-01]: No module-level imports added to bridge.py — all domain_registry imports are lazy inside show_domain command body"

patterns-established:
  - "Quantified guidance pattern: include specific thresholds (60 votes, 218 signatures, ~77% failure rates) rather than qualitative descriptions"
  - "CLI inspection command pattern: domain show <name> uses slug+name fallback for human-friendly name resolution"

requirements-completed: [DAP-01]

# Metrics
duration: 15min
completed: 2026-04-07
---

# Phase 27 Plan 01: Domain-Aware Prompts Summary

**Politics domain profile enriched with expert-level quantified guidance (filibuster=60 votes, discharge petition=218 signatures, stage-specific base rates) and scout domain show CLI command added for prompt injection inspection.**

## Performance

- **Duration:** ~15 min
- **Started:** 2026-04-07T00:00:00Z
- **Completed:** 2026-04-07
- **Tasks:** 2
- **Files modified:** 2

## Accomplishments
- Replaced stub guidance strings in `_POLITICS_PROFILE` with deeply quantified expert content: cloture thresholds, kill-point taxonomy, 5-step calibration protocol, stage-specific failure rates (~77% for divided-government cloture)
- `context_focus_areas` updated to 7 items with specific procedural detail (exact gate names, quantified fundraising correlates, historical base rate citations)
- Added `scout domain show <name>` CLI command that prints full profile preview with 300-char truncations for all string fields
- Command handles direct name lookup ("politics"), Polymarket slug resolution ("electoral-politics" resolves via name-prefix match), and unknown slugs (yellow warning + default profile)
- All 37 existing domain_registry tests continue to pass with enriched content

## Task Commits

Each task was committed atomically:

1. **Task 1: Enrich _POLITICS_PROFILE guidance strings** - `666abcf` (feat)
2. **Task 2: Add scout domain show CLI command** - `ef3f4c5` (feat)

**Plan metadata:** (docs commit - see below)

## Files Created/Modified
- `scout/domain_registry.py` - Enriched `_POLITICS_PROFILE` with quantified political domain knowledge across all 4 guidance fields
- `scout/cli/bridge.py` - Added `domain_cli` group with `show_domain` subcommand + registered `cli.add_command(domain_cli, "domain")`

## Decisions Made
- `show_domain` secondary lookup uses `registered_profile.name in name` (substring check) to handle Polymarket slugs like `electoral-politics` that aren't in POLITICS_CATEGORIES but contain the profile name `politics`
- All imports inside command body (`from rich.console import Console`, `from scout.domain_registry import ...`) — no module-level imports added per plan's success criteria
- `_REGISTRY.values()` deduplicated via `seen: set[str]` in secondary lookup to avoid redundant profile comparisons (all 112 slugs point to the same profile)

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing Critical] Secondary name-prefix lookup in show_domain**
- **Found during:** Task 2 verification
- **Issue:** `electoral-politics` is not in POLITICS_CATEGORIES, so `get_domain_profile("electoral-politics")` returned the default profile instead of the politics profile. The plan's done criteria requires it to show the same politics profile.
- **Fix:** Added secondary lookup block in `show_domain` that checks `registered_profile.name in name` after slug lookup returns default. This resolves "electoral-politics" to politics profile since "politics" IS in "electoral-politics".
- **Files modified:** `scout/cli/bridge.py`
- **Verification:** Click test runner confirms `electoral-politics` shows `Politics & Geopolitics` profile with no warning
- **Committed in:** `ef3f4c5` (Task 2 commit)

---

**Total deviations:** 1 auto-fixed (1 missing critical)
**Impact on plan:** Necessary for correctness — plan explicitly requires electoral-politics to resolve to politics profile. No scope creep.

## Issues Encountered
- Windows terminal (Rich console) does not display colored output to bash stdout due to UTF-8/encoding issue (pre-existing, quick-8 already noted this). Output verified via Click's test runner which captures correctly.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- Politics domain profile now contains expert-level guidance that steers LLM agents toward relevant procedural signals and quantified base rates
- `scout domain show <name>` enables developers to inspect injected prompt content before running scans
- Future domain profiles (sports, crypto, etc.) can follow the same quantified guidance pattern established here

---
*Phase: 27-phase-27-domain-aware-prompts*
*Completed: 2026-04-07*
