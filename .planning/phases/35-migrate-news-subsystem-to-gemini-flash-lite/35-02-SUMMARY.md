---
phase: 35-migrate-news-subsystem-to-gemini-flash-lite
plan: "02"
subsystem: news
tags: [gemini, llm-dispatch, news-checker, news-reeval, news-daemon, architecture, python]

# Dependency graph
requires:
  - phase: 35-01
    provides: call_gemini_json(), GeminiResult, Settings.scout_news_llm, Settings.gemini_api_key

provides:
  - Provider dispatch in check_news_for_trade() via SCOUT_NEWS_LLM
  - llm_provider field on NewsCheckResult
  - Provider dispatch in reeval_on_news() for Bear+Bull agents via SCOUT_NEWS_LLM
  - llm_provider field on ReEvalResult
  - Startup log in news_daemon showing active provider
  - ARCHITECTURE.md with multi-provider LLM constraint documentation

affects:
  - news_daemon.py (consumers of NewsCheckResult and ReEvalResult see new llm_provider field)
  - Any phase reading NewsCheckResult or ReEvalResult (backward compatible — new field has default)

# Tech tracking
tech-stack:
  added: []
  patterns:
    - Provider dispatch pattern: settings.scout_news_llm gates Gemini vs. Claude CLI
    - Fallback chain: gemini-flash-lite -> claude-cli on Gemini failure (logged as warning)
    - Provider tag propagation: llm_provider_tag threaded from dispatch to result dataclass

key-files:
  created:
    - ARCHITECTURE.md
  modified:
    - scout/news_checker.py
    - scout/news_reeval.py
    - scout/news_daemon.py

key-decisions:
  - "SCOUT_NEWS_LLM=claude (default): zero code path changes — _call_claude_cli() identical to old _call_api()"
  - "_call_gemini() returns raw text string (not parsed dict) so _parse_response() works identically for both providers"
  - "Bear and bull provider tags compared — if they differ (edge case: mixed fallback), provider tag is 'bear_prov/bull_prov'"
  - "Sentinel NewsCheckResult in check_all_open_trades() gets llm_provider='unknown' to distinguish from normal failures"

requirements-completed:
  - LLM provider dispatch in news_checker/news_reeval
  - backward compatibility with SCOUT_NEWS_LLM=claude default

# Metrics
duration: 20min
completed: 2026-04-10
---

# Phase 35 Plan 02: News Subsystem Provider Dispatch Summary

**Gemini Flash-Lite provider dispatch wired into news_checker and news_reeval — SCOUT_NEWS_LLM=claude (default) is zero-change; =gemini-flash-lite routes through Gemini with Claude CLI fallback**

## Performance

- **Duration:** ~20 min
- **Started:** 2026-04-10T00:00:00Z
- **Completed:** 2026-04-10T00:20:00Z
- **Tasks:** 2 auto + 1 human-verify checkpoint
- **Files modified:** 4 (3 modified, 1 created)

## Accomplishments

- Added `llm_provider` field to `NewsCheckResult` (default `"claude"`) and `ReEvalResult` (default `"claude"`)
- Extracted `_call_claude_cli()` from inline `_call_api()` in `check_news_for_trade()` — identical behavior, module-level scope
- Added `_call_gemini()` wrapping `call_gemini_json()` from the Plan 01 gemini_client
- Rewrote `check_news_for_trade()` with `_dispatch()` routing on `settings.scout_news_llm`; Gemini failure triggers Claude CLI fallback with `"gemini-flash-lite->claude-fallback"` tag
- Renamed `_call_agent()` to `_call_agent_claude_cli()` in news_reeval.py — no behavior change
- Added `_call_agent_gemini()` and `_call_agent_dispatch()` using same fallback pattern
- Updated `reeval_on_news()` to dispatch Bear+Bull through `_call_agent_dispatch()` via `asyncio.gather()`
- Added startup log to `news_daemon.run_daemon()`: `"news-daemon starting with llm_provider=<value>"`
- Created `ARCHITECTURE.md` documenting the multi-provider LLM constraint and CLI subprocess pattern

## Task Commits

Each task was committed atomically:

1. **Task 1: news_checker.py provider dispatch** — `c660d20` (feat)
2. **Task 2: news_reeval + news_daemon + ARCHITECTURE.md** — `936eb23` (feat)

## Files Created/Modified

- `scout/news_checker.py` — Provider dispatch + `llm_provider` field on `NewsCheckResult`
- `scout/news_reeval.py` — Provider dispatch + `llm_provider` field on `ReEvalResult`
- `scout/news_daemon.py` — Startup log with active provider
- `ARCHITECTURE.md` — Multi-provider LLM constraint + CLI subprocess pattern docs

## Decisions Made

- `SCOUT_NEWS_LLM=claude` default: zero code path changes — `_call_claude_cli()` body is byte-for-byte identical to the old `_call_api()` logic.
- `_call_gemini()` returns raw text string (not parsed dict) so `_parse_response()` works identically for both providers without modification.
- Bear and bull provider tags compared at the end of `reeval_on_news()`; if they differ (edge case where one fallsback and the other doesn't), provider tag is `"bear_prov/bull_prov"`.
- Sentinel `NewsCheckResult` in `check_all_open_trades()` gets `llm_provider="unknown"` to distinguish from normal Claude failures.

## Deviations from Plan

### Auto-fixed Issues

None — plan executed exactly as written.

### Notes

- Test runner in this environment requires `uv run python -m pytest` (not bare `python`/`py`) since google-genai is only in the uv-managed venv. All 21 tests pass.

## Self-Check: PASSED

- `scout/news_checker.py` exists and has `_call_claude_cli`, `_call_gemini`, `llm_provider` field
- `scout/news_reeval.py` exists and has `_call_agent_dispatch`, `llm_provider` field on ReEvalResult
- `scout/news_daemon.py` exists and has startup log
- `ARCHITECTURE.md` exists with "Multi-provider LLM" section
- Commits `c660d20` and `936eb23` confirmed in git log
- 21 tests pass: `uv run python -m pytest tests/test_news_checker.py tests/test_news_reeval.py -x -q`

---
*Phase: 35-migrate-news-subsystem-to-gemini-flash-lite*
*Completed: 2026-04-10*
