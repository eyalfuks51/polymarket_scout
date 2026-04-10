---
phase: 36-migrate-context-engine-to-gemini-flash-grounding
plan: "03"
subsystem: context-engine
tags:
  - gemini
  - context-engine
  - provider-dispatch
  - paper-trader
dependency_graph:
  requires:
    - 36-01  # GeminiGroundedResult + call_gemini_grounded_json
    - 36-02  # ContextReport.llm_provider field + DB migration
  provides:
    - Provider dispatch in generate_context_report
    - _build_context_prompt shared helper
    - _generate_context_claude extracted sync function
    - _generate_context_gemini with sanity checks + fallback
    - context_llm_provider populated in PaperTradeLogRow
  affects:
    - scout/context_engine.py
    - scout/paper_trader.py
tech_stack:
  patterns:
    - asyncio.to_thread for sync provider calls in async context
    - Fail-safe dispatch: unknown SCOUT_CONTEXT_LLM routes to Claude
    - Sanity-range check on llm_adjustment before accepting Gemini response
key_files:
  modified:
    - scout/context_engine.py
    - scout/paper_trader.py
decisions:
  - "_build_context_prompt() extracts prompt construction shared by both providers — byte-identical prompts regardless of LLM"
  - "Gemini sanity range is [-0.15, +0.15] — wider than the clamped output range of [-0.10, +0.10] to catch truly anomalous responses while still applying _parse_response clamping"
  - "Fallback provider string is 'gemini-flash->claude-fallback' — distinguishes from pure Claude runs in paper_trade_logs for attribution analysis"
  - "Unknown SCOUT_CONTEXT_LLM values fall through to Claude (else branch) — fail-safe, no exceptions on misconfiguration"
metrics:
  duration: "~8 min"
  completed_date: "2026-04-11"
  tasks_completed: 2
  files_modified: 2
---

# Phase 36 Plan 03: Context Engine Provider Dispatch Summary

**One-liner:** Provider dispatch for context_engine — `_build_context_prompt` shared helper + Gemini 2.5 Flash grounding path with automatic Claude fallback, `context_llm_provider` written to paper_trade_logs.

## What Was Built

Refactored `scout/context_engine.py` to support dual-provider context generation via `SCOUT_CONTEXT_LLM` environment variable. The old monolithic `generate_context_report()` with an inner `_call_api()` closure was decomposed into four clearly-named functions:

- `_build_context_prompt(market, domain_profile)` — shared prompt builder, same output for both providers
- `_generate_context_claude(market, domain_profile)` — extracted Claude CLI subprocess path (sync)
- `_generate_context_gemini(market, domain_profile)` — Gemini 2.5 Flash with grounding (sync, returns None on failure)
- `generate_context_report(market, domain_profile)` — async dispatcher reading `settings.scout_context_llm`

Updated `scout/paper_trader.py` to write `context_llm_provider` to `PaperTradeLogRow` from `report.context.llm_provider`, with a None guard for pipelines where context is not populated.

## Tasks Completed

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 1 | Extract _build_context_prompt and refactor context_engine dispatch | f2c5592 | scout/context_engine.py |
| 2 | Update paper_trader.py to populate context_llm_provider | 300022f | scout/paper_trader.py |

## Verification Results

All four plan verifications passed:
1. `from scout.context_engine import generate_context_report` — no ImportError
2. `GEMINI_API_KEY=invalid SCOUT_CONTEXT_LLM=gemini-flash uv run python -m scout.context_engine --help` — starts cleanly
3. `_build_context_prompt(mock_market)` returns 2013 chars containing "context aggregator"
4. `PaperTradeLogRow.__table__.columns` includes `context_llm_provider`

## Deviations from Plan

None — plan executed exactly as written.

## Self-Check: PASSED

- scout/context_engine.py — modified (f2c5592)
- scout/paper_trader.py — modified (300022f)
- Both commits confirmed in git log
