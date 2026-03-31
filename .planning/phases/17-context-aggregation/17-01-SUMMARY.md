---
phase: "17-context-aggregation"
plan: "01"
subsystem: "context-engine"
tags: [llm, anthropic, web-search, context-aggregation, fair-value]

dependency_graph:
  requires:
    - scout/market_data.py (MarketData dataclass)
    - anthropic SDK (messages.create with web_search tool)
  provides:
    - scout/context_engine.py (ContextReport, generate_context_report, CLI)
  affects:
    - scout/fair_value.py (CLI message updated; llm_adjustment integration point ready for Phase 19)

tech_stack:
  added:
    - anthropic SDK client (sync, wrapped in asyncio.to_thread for async interface)
  patterns:
    - asyncio.to_thread for sync SDK in async context
    - _extract_json pattern (JSON from text blocks with markdown fence stripping)
    - @dataclass for v2.0 internal types (consistent with project convention)
    - unittest.mock.patch for mocking anthropic module in tests

key_files:
  created:
    - scout/context_engine.py (278 lines — ContextReport, SYSTEM_PROMPT, generate_context_report, CLI)
    - tests/test_context_engine.py (350 lines — 21 tests, 7 test classes, fully mocked)
  modified:
    - scout/fair_value.py (1 line — "Phase 17 pending" -> "run context_engine first")

decisions:
  - SYSTEM_PROMPT enforces "context aggregator, NOT probability oracle" with explicit "Do NOT output a probability estimate" instruction
  - asyncio.to_thread wraps the sync anthropic SDK for async interface (vs anthropic.AsyncAnthropic) — consistent with project async pattern
  - _extract_json reuses same pattern as scout/analysis/claude_runner.py (markdown fence stripping, outer braces fallback)
  - llm_adjustment clamped both in _parse_response (defense in depth) and intended to also be clamped in compute_fair_value

metrics:
  duration_minutes: 4
  completed_date: "2026-03-31"
  tasks_completed: 2
  tasks_total: 2
  files_created: 2
  files_modified: 1
  tests_added: 21
  tests_passing: 21
---

# Phase 17 Plan 01: Context Aggregation Engine Summary

**One-liner:** Claude Sonnet context aggregator with web search producing structured ContextReport (news, analogies, resolution nuances, structural factors) and bounded llm_adjustment [-0.10, +0.10].

## What Was Built

### scout/context_engine.py

**ContextReport dataclass** — 6 fields:
- `news_summary: list[str]` — 3-5 recent news bullets
- `comparable_events: list[str]` — historical analogies with outcomes
- `resolution_nuances: str` — analysis of what triggers YES vs NO
- `structural_factors: list[str]` — market structure observations
- `llm_adjustment: float` — clamped to [-0.10, +0.10]
- `adjustment_reasoning: str` — explicit reasoning for direction/magnitude

**SYSTEM_PROMPT constant** — enforces context aggregator role:
- "You are a context aggregator for prediction markets, NOT a probability oracle."
- "Do NOT output a probability estimate."
- Includes full JSON schema for structured output

**generate_context_report(market: MarketData) -> ContextReport** — async function:
- Builds user prompt with market question, price (as %), resolution criteria, end date
- Calls `claude-sonnet-4-20250514` with `web_search_20250305` tool (max 5 uses)
- Uses `asyncio.to_thread` to wrap sync Anthropic SDK
- Parses JSON from text content blocks via `_parse_response()`

**_parse_response() helper** — filters text blocks, extracts JSON, clamps adjustment

**CLI entry point** — Rich panels showing news bullets (numbered), comparable events, resolution nuances, structural factors, color-coded adjustment, reasoning in dim text

### tests/test_context_engine.py

21 tests across 7 test classes — all mocked (no real API calls):

| Class | Tests | What |
|-------|-------|------|
| TestContextReportDataclass | 2 | Field presence and types |
| TestGenerateContextReport | 2 | Returns ContextReport, fields match response |
| TestLLMAdjustmentClamping | 4 | +0.25->+0.10, -0.30->-0.10, within bounds, zero |
| TestNewsSummaryFormat | 3 | Is list, items are strings, count reasonable |
| TestSystemPrompt | 3 | Contains "context aggregator", "NOT probability oracle", "do not output" |
| TestAPICallParameters | 3 | Model, web_search tool, system prompt |
| TestUserPrompt | 4 | Includes question, price, resolution criteria, end date |

## Integration Point

Phase 19 pipeline will call:
```python
report = await generate_context_report(market)
result = compute_fair_value(market.market_price, llm_adjustment=report.llm_adjustment)
```

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Lint] Fixed ruff E501 line-too-long errors**
- Found during: Task 2 verification
- Issue: 4 lines exceeded 100-char limit in context_engine.py and test_context_engine.py
- Fix: Split long strings in test fixture and refactored ternary in CLI display function
- Files modified: scout/context_engine.py, tests/test_context_engine.py
- Commit: cd358b5

## Self-Check

### Files Exist
- scout/context_engine.py: FOUND
- tests/test_context_engine.py: FOUND
- scout/fair_value.py (modified): FOUND

### Commits
- 5a747fa: feat(17-01): implement context aggregation engine with Anthropic SDK
- cd358b5: feat(17-01): add CLI entry point and polish fair_value.py message

## Self-Check: PASSED
