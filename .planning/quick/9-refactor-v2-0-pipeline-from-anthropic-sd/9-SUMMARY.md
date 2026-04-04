---
phase: quick-9
plan: 01
subsystem: v2.0-pipeline
tags: [refactor, cli-subprocess, anthropic-sdk-removal, context-engine, debate]
dependency_graph:
  requires: [scout/analysis/claude_runner.py (pattern reference)]
  provides: [CLI-based context aggregation, CLI-based adversarial debate agents]
  affects: [scout/context_engine.py, scout/debate.py, scout/config.py, pyproject.toml]
tech_stack:
  removed: [anthropic>=0.20 SDK]
  patterns: [subprocess.Popen + claude CLI, asyncio.to_thread, shell=_IS_WINDOWS]
key_files:
  modified:
    - scout/context_engine.py
    - scout/debate.py
    - scout/config.py
    - pyproject.toml
decisions:
  - "CLI short model names used: sonnet (not claude-sonnet-4-20250514), opus (not claude-opus-4-20250514)"
  - "System prompt prepended to user prompt in full_prompt — CLI has no --system flag"
  - "_call_cli() shared helper introduced in debate.py for all three agents (DRY)"
  - "_compute_agent_usage now reads total_cost_usd directly from CLI JSON (no manual cost computation)"
  - "Retry exception types changed from anthropic.APIError to (ValueError, subprocess.TimeoutExpired, OSError)"
metrics:
  duration: 12
  completed_date: "2026-04-04"
  tasks_completed: 2
  files_modified: 4
---

# Quick Task 9: Refactor v2.0 Pipeline from Anthropic SDK to Claude CLI Summary

**One-liner:** Replace Anthropic SDK direct API calls in context_engine.py and debate.py with Claude CLI subprocess invocation matching the established claude_runner.py pattern, removing the anthropic package dependency entirely.

## Tasks Completed

| Task | Description | Commit | Files |
|------|-------------|--------|-------|
| 1 | Refactor context_engine.py and debate.py from SDK to CLI subprocess | 2e5ae6e | scout/context_engine.py, scout/debate.py |
| 2 | Remove anthropic SDK dependency and clean up config | e93df6b | pyproject.toml, scout/config.py |

## What Changed

### context_engine.py

- Removed `import anthropic`
- Added `import platform, shutil, subprocess` + module constants `_CLAUDE_BIN`, `_IS_WINDOWS`, `_TIMEOUT`
- Changed `_MODEL` from `"claude-sonnet-4-20250514"` to `"sonnet"` (CLI short name)
- Removed `_MAX_SEARCH_USES` constant (SDK-specific tool configuration)
- Rewrote `_parse_response(response)` to `_parse_response(raw_text: str)` — accepts CLI result string directly, removes content-block iteration
- Rewrote `_call_api()` inside `generate_context_report()` to use subprocess.Popen with the claude CLI, prepending SYSTEM_PROMPT to user prompt
- `asyncio.to_thread(_call_api)` preserved — same async interface

### debate.py

- Removed `import anthropic`
- Added `import json, platform, shutil, subprocess` + module constants `_CLAUDE_BIN`, `_IS_WINDOWS`, `_TIMEOUT`
- Changed `_MODEL` from `"claude-opus-4-20250514"` to `"opus"` (CLI short name)
- Removed `_MAX_SEARCH_USES`, `_OPUS_INPUT_COST_PER_MTOK`, `_OPUS_OUTPUT_COST_PER_MTOK` constants
- Added shared `_call_cli(system_prompt, user_prompt, model)` helper returning `(result_text, cli_data_dict)`
- Rewrote `_compute_agent_usage(cli_data: dict)` — reads input_tokens, output_tokens, total_cost_usd from CLI JSON wrapper directly
- Rewrote all three `_parse_*_response` functions to accept `raw_text: str` (removed content-block iteration)
- Rewrote `_run_bear`, `_run_bull`, `_run_calibrator` inner `_call_api()` functions to use `_call_cli()`
- Changed retry exception: `anthropic.APIError` → `(ValueError, subprocess.TimeoutExpired, OSError)`
- `asyncio.to_thread()` wrappers preserved for all three agents — bear/bull parallelism unchanged

### pyproject.toml

- Removed `"anthropic>=0.20"` from dependencies list

### scout/config.py

- Removed `anthropic_api_key` field from `Settings` dataclass

## Verification

All success criteria met:

- `grep -r "import anthropic" scout/` returns zero matches
- `grep "anthropic" pyproject.toml` returns zero matches
- `py -c "from scout.context_engine import generate_context_report"` succeeds
- `py -c "from scout.debate import run_debate"` succeeds
- `py -c "from scout.config import get_settings; s = get_settings()"` succeeds without anthropic_api_key
- All public interfaces preserved: `ContextReport`, `DebateResult`, `BearCase`, `BullCase`, `AgentUsage`
- `asyncio.to_thread` parallelism preserved for bear/bull in debate.py

## Deviations from Plan

None — plan executed exactly as written.

## Self-Check: PASSED

- scout/context_engine.py: exists, contains `subprocess.Popen`, no `import anthropic`
- scout/debate.py: exists, contains `subprocess.Popen`, no `import anthropic`, has `_call_cli` helper
- scout/config.py: `anthropic_api_key` field removed
- pyproject.toml: `anthropic>=0.20` line removed
- Commits 2e5ae6e and e93df6b confirmed in git log
