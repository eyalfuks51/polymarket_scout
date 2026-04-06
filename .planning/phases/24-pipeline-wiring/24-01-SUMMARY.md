---
phase: 24-pipeline-wiring
plan: 01
subsystem: context_engine + debate
tags: [domain-profiles, prompt-injection, backward-compatible, tdd]
requirements: [WIRE-01, WIRE-02]

dependency_graph:
  requires:
    - 23-01 (_POLITICS_PROFILE and _DEFAULT_PROFILE populated in domain_registry.py)
    - scout/domain_registry.py (DomainProfile dataclass, get_domain_profile)
  provides:
    - generate_context_report(market, domain_profile=None) — Optional[DomainProfile] injection hook
    - run_debate(market, context, fv_result, domain_profile=None) — Optional[DomainProfile] injection hook
  affects:
    - 24-02 (pipeline wiring — will call these functions with domain_profile=profile)

tech_stack:
  added: []
  patterns:
    - TYPE_CHECKING guard for DomainProfile import (avoids circular import risk)
    - Falsy-check injection pattern (if domain_profile and domain_profile.field:)
    - TDD: RED commit → GREEN commit cycle per task

key_files:
  created: []
  modified:
    - scout/context_engine.py
    - scout/debate.py
    - tests/test_context_engine.py
    - tests/test_debate.py

decisions:
  - TYPE_CHECKING guard used for DomainProfile import in both modules — avoids any future circular import risk at zero runtime cost
  - Injection uses falsy check (if domain_profile and domain_profile.field) — single pattern handles both None and empty-string/_DEFAULT_PROFILE cases
  - context_engine injects as "Domain Focus Areas:\n- {item}" bullet list — readable structure in prompt
  - debate agents inject as "Domain Guidance:\n{text}" — consistent label across all three agents

metrics:
  duration: 30
  completed: "2026-04-06"
  tasks_completed: 2
  files_modified: 4
  tests_added: 10
---

# Phase 24 Plan 01: Domain Profile Injection into LLM Prompts Summary

Optional[DomainProfile] parameters added to generate_context_report and run_debate with falsy-check injection — politics guidance flows into LLM prompts when profile is non-None and non-empty; None/default profile is byte-for-byte identical to pre-v2.1.

## What Was Built

### Task 1: Wire domain_profile into generate_context_report

Modified `scout/context_engine.py`:
- Added `domain_profile: DomainProfile | None = None` parameter
- Added `TYPE_CHECKING` guard import for `DomainProfile`
- Inside `_call_api()` closure: builds `system` from `SYSTEM_PROMPT`, appends `context_system_prompt` when truthy, appends `"Domain Focus Areas:\n"` bullet list when `context_focus_areas` is non-empty
- `full_prompt = system + "\n\n" + user_prompt`

Added `TestDomainInjection` class to `tests/test_context_engine.py` (4 tests):
- `test_no_profile_prompt_unchanged` — None default produces SYSTEM_PROMPT prefix, no Domain Focus Areas
- `test_politics_profile_injects_context_system_prompt` — _POLITICS_PROFILE's context_system_prompt appears in full_prompt
- `test_politics_profile_injects_focus_areas` — "Domain Focus Areas:" section with bullet items present
- `test_default_profile_no_injection` — _DEFAULT_PROFILE (empty strings/list) identical to no-profile case

### Task 2: Wire domain_profile into run_debate agent prompts

Modified `scout/debate.py`:
- Added `domain_profile` param to `_run_bear`, `_run_bull`, `_run_calibrator` with None defaults
- Each agent builds a local `{agent}_system` variable, appends `"\n\nDomain Guidance:\n{guidance}"` when guidance field is truthy
- Added `domain_profile` param to `_run_bear_with_retry`, `_run_bull_with_retry` (forwarded)
- Added `domain_profile` param to `run_debate` (forwarded to all agent calls via closures and direct calls)

Added `TestDomainGuidanceInjection` class to `tests/test_debate.py` (6 tests):
- `test_bear_no_profile_system_prompt_unchanged` — BEAR_SYSTEM_PROMPT captured exactly
- `test_bear_politics_profile_injects_guidance` — bear_domain_guidance appended with "Domain Guidance:" label
- `test_bull_politics_profile_injects_guidance` — bull_domain_guidance appended
- `test_calibrator_politics_profile_injects_guidance` — calibrator_domain_guidance appended
- `test_default_profile_no_injection` — _DEFAULT_PROFILE produces identical base BEAR_SYSTEM_PROMPT
- `test_run_debate_passes_domain_profile_through` — domain_profile forwarded to all retry/calibrator mocks

## Verification

```
py -m pytest tests/test_context_engine.py -k "TestContextReportDataclass or TestSystemPrompt or TestDomainInjection" -q
9 passed

py -m pytest tests/test_debate.py -q
77 passed
```

All new tests pass. All pre-existing debate tests (71) continue to pass.

Note: 16 pre-existing failures in test_context_engine.py (TestGenerateContextReport, TestLLMAdjustmentClamping, TestNewsSummaryFormat, TestAPICallParameters, TestUserPrompt) are unrelated to this plan — they patch `scout.context_engine.anthropic` which was removed in quick-9 when the Anthropic SDK was replaced with the Claude CLI subprocess pattern. These failures predate this plan.

## Commits

| Task | Commit | Description |
|------|--------|-------------|
| Task 1 RED | a8adb69 | test(24-01): add failing TestDomainInjection tests |
| Task 1 GREEN | a51f844 | feat(24-01): wire domain_profile into generate_context_report |
| Task 2 RED | 37a80e2 | test(24-01): add failing TestDomainGuidanceInjection tests |
| Task 2 GREEN | 6f423f0 | feat(24-01): wire domain_profile into run_debate agent prompts |

## Deviations from Plan

None — plan executed exactly as written.

## Self-Check: PASSED

Files exist:
- scout/context_engine.py — FOUND
- scout/debate.py — FOUND
- tests/test_context_engine.py — FOUND
- tests/test_debate.py — FOUND
- .planning/phases/24-pipeline-wiring/24-01-SUMMARY.md — FOUND

Commits verified: a8adb69, a51f844, 37a80e2, 6f423f0 — all 4 present in git log.
