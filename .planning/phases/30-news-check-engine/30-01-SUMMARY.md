---
phase: 30-news-check-engine
plan: 01
subsystem: api
tags: [claude-cli, subprocess, news, materiality, paper-trading, rich, click]

# Dependency graph
requires:
  - phase: 29-v2-0-portfolio-management
    provides: get_pending_trades() from paper_trader.py and PaperTradeLogRow model
provides:
  - NewsCheckResult dataclass with materiality verdict per open trade
  - check_news_for_trade() — Claude Sonnet CLI subprocess with web search per trade
  - check_all_open_trades() — batch check with individual failure resilience
  - scout news-check CLI command — Rich table output of materiality assessments
affects: [31-news-action-engine, 32-news-scheduler]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Claude CLI subprocess pattern reused from context_engine.py (asyncio.to_thread + subprocess.Popen)"
    - "Materiality threshold applied post-parse to override LLM's is_material for consistency"
    - "Batch failure resilience: individual trade check errors append sentinel result instead of aborting"

key-files:
  created:
    - scout/news_checker.py
    - tests/test_news_checker.py
  modified:
    - scout/cli/bridge.py

key-decisions:
  - "Materiality threshold applied by _parse_response using estimated_shift_pp > 5.0 (strict), overriding LLM is_material field for consistency"
  - "check_all_open_trades catches per-trade exceptions and appends failure sentinel NewsCheckResult (is_material=False, summary='News check failed: {error}') to preserve full batch output"

patterns-established:
  - "news-check CLI: sync Click handler -> asyncio.run(_news_check_async()) -> check_all_open_trades(session)"
  - "_parse_response signature: (raw_text, condition_id, market_question, side) -> NewsCheckResult"

requirements-completed: [NEWS-01, NEWS-02, NEWS-03]

# Metrics
duration: 25min
completed: 2026-04-08
---

# Phase 30 Plan 01: News Check Engine Summary

**Claude Sonnet CLI subprocess news materiality checker: NewsCheckResult dataclass, _parse_response with >5pp threshold, check_all_open_trades with failure resilience, and scout news-check Rich table CLI command**

## Performance

- **Duration:** ~25 min
- **Started:** 2026-04-08T15:37:00Z
- **Completed:** 2026-04-08T16:02:00Z
- **Tasks:** 2
- **Files modified:** 3

## Accomplishments

- Built `scout/news_checker.py` with NewsCheckResult dataclass, `_extract_json` helper (identical to context_engine.py), `_parse_response` with >5pp materiality threshold, `check_news_for_trade()` via Claude CLI subprocess, and `check_all_open_trades()` with per-trade failure resilience
- Added `scout news-check` Click command to bridge.py with Rich table rendering: one row per open trade showing question, side, verdict (MATERIAL/not material), direction (UP/DOWN/—), estimated shift pp, and summary
- 12 unit tests covering: material/not-material threshold, exactly-5pp boundary, LLM override consistency, clamping to [0,100], missing fields, invalid JSON, empty articles, and checked_at population

## Task Commits

Each task was committed atomically:

1. **Task 1: NewsCheckResult + _parse_response + check_news_for_trade** - `79d1a48` (feat + test, TDD)
2. **Task 2: news-check CLI command** - `711ba27` (feat)

**Plan metadata:** (docs commit below)

## Files Created/Modified

- `scout/news_checker.py` — NewsCheckResult dataclass, _extract_json, _parse_response, check_news_for_trade, check_all_open_trades
- `tests/test_news_checker.py` — 12 unit tests for _parse_response behaviors
- `scout/cli/bridge.py` — news-check command + _news_check_async() with Rich table

## Decisions Made

- Materiality threshold (`estimated_shift_pp > 5.0`) is enforced in `_parse_response` by overriding the LLM's own `is_material` field — this prevents inconsistencies when the LLM's boolean disagrees with its numeric estimate
- `check_all_open_trades` catches individual trade check failures and appends a sentinel `NewsCheckResult` (is_material=False, summary="News check failed: {error}") rather than raising — preserves full batch visibility when one trade's web search fails

## Deviations from Plan

None — plan executed exactly as written.

## Issues Encountered

None — the subprocess pattern from `context_engine.py` was clean to replicate.

## User Setup Required

None — no external service configuration required. The `claude` CLI binary must be on PATH (pre-existing requirement from context_engine.py usage).

## Next Phase Readiness

- `scout news-check` is live and ready for use with a populated paper trade portfolio
- Phase 31 (News Action Engine) can import `check_all_open_trades` and `NewsCheckResult` directly from `scout.news_checker`
- The `is_material`, `direction`, and `estimated_shift_pp` fields on NewsCheckResult are the primary inputs Phase 31 will consume for HOLD/ADD/EXIT decision logic

---
*Phase: 30-news-check-engine*
*Completed: 2026-04-08*
