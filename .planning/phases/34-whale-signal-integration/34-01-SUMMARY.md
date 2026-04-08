---
phase: 34-whale-signal-integration
plan: "01"
subsystem: api
tags: [whale, news-reeval, news-daemon, cli, httpx, polymarket]

# Dependency graph
requires:
  - phase: 32-news-velocity-scheduler
    provides: _run_news_cycle_async budget enforcement loop
  - phase: 31-news-action-engine
    provides: reeval_on_news() Bear/Bull mini-debate engine
  - phase: 12-whale-tracker
    provides: WhaleTracker + WhaleSignal from scout/analysis/whale.py

provides:
  - scout/whale_signals.py — WhaleSignalResult dataclass + get_whale_signal_for_trade() async function
  - reeval_on_news() accepting optional whale_signal kwarg — whale context injected into Bear/Bull prompt
  - _run_news_cycle_async fetches whale signal for material trades and passes to reeval_on_news
  - scout whale-check CLI command — Rich table with whale signals for all open trades

affects:
  - news-velocity-pipeline
  - reeval-prompt-content
  - cli-commands

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Zero-signal fallback: network errors return zero-signal WhaleSignalResult, never propagate up"
    - "Lazy import inside async function matches existing news_checker/news_reeval import pattern in daemon"
    - "TYPE_CHECKING guard for WhaleSignalResult in news_reeval.py avoids circular imports at runtime"

key-files:
  created:
    - scout/whale_signals.py
  modified:
    - scout/news_reeval.py
    - scout/news_daemon.py
    - scout/cli/bridge.py

key-decisions:
  - "WhaleSignalResult is a separate dataclass from WhaleSignal — adds lookback_hours field and is the public contract for the news pipeline (not tied to DB persistence)"
  - "Zero-signal fallback on httpx.HTTPError and broad Exception: news cycle must never fail due to whale API outage"
  - "TYPE_CHECKING guard for WhaleSignalResult import in news_reeval.py prevents circular import at runtime; runtime check is None-check only"
  - "Whale API call uses httpx (no Sonnet) so no budget charge in _run_news_cycle_async"
  - "whale-check CLI exits cleanly with yellow 'No open trades' message when portfolio is empty"

patterns-established:
  - "Whale signal fetch: always try/finally tracker.close() regardless of success/failure"
  - "Lazy import inside _run_news_cycle_async: from scout.whale_signals import get_whale_signal_for_trade placed inside function body matching existing news_checker/news_reeval lazy imports"

requirements-completed:
  - WHALE-01
  - WHALE-02
  - WHALE-03
  - WHALE-04

# Metrics
duration: 20min
completed: 2026-04-08
---

# Phase 34 Plan 01: Whale Signal Integration Summary

**Whale signal plumbing installed: get_whale_signal_for_trade() feeds direction/count/volume into Bear/Bull reeval prompts via news daemon, with on-demand CLI scanning via `scout whale-check`**

## Performance

- **Duration:** 20 min
- **Started:** 2026-04-08T17:11:44Z
- **Completed:** 2026-04-08T17:31:00Z
- **Tasks:** 2
- **Files modified:** 4

## Accomplishments

- Created `scout/whale_signals.py` — shared whale signal contract with WhaleSignalResult dataclass and get_whale_signal_for_trade() async function; network failures return zero-signal (never propagate)
- Updated `reeval_on_news()` with optional `whale_signal` parameter; when provided, appends a "Whale Signal (last Xh)" block (direction, YES/NO wallet counts, USD volume, aligned) to the Bear/Bull user prompt
- Wired `_run_news_cycle_async` to fetch whale signal for each material trade using httpx (no Sonnet budget charge) then pass it to reeval_on_news
- Added `scout whale-check` CLI command: loops open paper trades, fetches whale signal for each, renders a Rich table with Market Question / Side / Direction / YES Whales / NO Whales / Volume / Aligned columns; exits cleanly with "No open trades" message on empty portfolio

## Task Commits

Each task was committed atomically:

1. **Task 1: Create scout/whale_signals.py** - `6974196` (feat)
2. **Task 2: Inject whale context into reeval pipeline and add whale-check CLI** - `d8000f2` (feat)

**Plan metadata:** (pending final docs commit)

## Files Created/Modified

- `scout/whale_signals.py` — WhaleSignalResult dataclass + get_whale_signal_for_trade() with zero-signal fallback
- `scout/news_reeval.py` — Added whale_signal param + TYPE_CHECKING import guard + prompt injection
- `scout/news_daemon.py` — Fetches whale signal for material trades, logs result, passes to reeval_on_news
- `scout/cli/bridge.py` — Added whale-check command + _whale_check_async() helper

## Decisions Made

- WhaleSignalResult is a separate dataclass from WhaleSignal — adds `lookback_hours` field and is the public contract for the news pipeline, not tied to DB persistence layer
- Zero-signal fallback on both `httpx.HTTPError` and broad `Exception` catches: news cycle must never fail due to whale API outage; warning is logged but exception is swallowed
- TYPE_CHECKING guard for `WhaleSignalResult` import in `news_reeval.py` prevents circular import at runtime (scout.whale_signals imports scout.analysis.whale, whale_signals must not become a runtime dependency of news_reeval)
- No Sonnet budget charge for whale call in `_run_news_cycle_async` — httpx call to Polymarket Data API is free-tier, not a Claude API call
- `whale-check` exits cleanly with a "[yellow]No open trades — nothing to check.[/yellow]" message when portfolio is empty (plan truth verified)

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required. Whale signals use the same Polymarket Data API already configured for the whale tracker.

## Next Phase Readiness

- Whale signal plumbing complete — direction/count/volume context now flows into every Bear/Bull reeval debate for material news events
- `scout whale-check` provides on-demand visibility into whale positioning for open trades
- No blockers — all existing CLI commands (news-check, reeval-news, news-daemon) continue to work unchanged

---
*Phase: 34-whale-signal-integration*
*Completed: 2026-04-08*
