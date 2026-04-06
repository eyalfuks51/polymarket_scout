---
phase: quick-10
plan: 01
subsystem: pipeline-filters, paper-trader
tags: [spread-filter, position-cap, clob, market-data, paper-trading]
dependency_graph:
  requires: [scout.clients.clob, scout.market_data, scout.filters, scout.paper_trader]
  provides: [spread filtering via CLOB API, max open positions enforcement]
  affects: [scout.pipeline, scout.cli.bridge, tests.test_filters, tests.test_paper_trader]
tech_stack:
  added: []
  patterns: [CLOB /spread endpoint, open position count query, None-returning guard]
key_files:
  created: []
  modified:
    - scout/clients/clob.py
    - scout/market_data.py
    - scout/filters.py
    - scout/paper_trader.py
    - scout/pipeline.py
    - scout/cli/bridge.py
    - tests/test_filters.py
    - tests/test_paper_trader.py
decisions:
  - spread=None markets pass filter — CLOB call failure is non-blocking (data unavailable != wide spread)
  - MAX_OPEN_POSITIONS cap counts resolved_at IS NULL rows only — resolved trades dont consume capacity
  - log_buy_signal returns None (not raises) when cap reached — consistent with non-fatal caller pattern
metrics:
  duration: 15 min
  completed_date: "2026-04-06"
  tasks_completed: 2
  files_modified: 8
---

# Quick Task 10: Spread Filter and Max Open Positions Cap Summary

**One-liner:** Spread filter via CLOB /spread endpoint rejects markets with bid/ask > 8%; paper trader caps concurrent open trades at 20 using resolved_at IS NULL count.

## Tasks Completed

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 1 | Add spread to ClobClient, MarketData, and filters | 5736e93 | clob.py, market_data.py, filters.py, test_filters.py |
| 2 | Add MAX_OPEN_POSITIONS cap to paper_trader | 03c071a | paper_trader.py, pipeline.py, bridge.py, test_paper_trader.py |

## What Was Built

### Task 1: Spread Filter

- `ClobClient.get_spread(token_id)` — new `@with_retry()` async method calling `GET /spread?token_id={id}`, returns `float`
- `MarketData.spread: float | None = None` — new optional field with default None
- `fetch_market_data()` — fetches spread after midpoint with `try/except` fallback (non-fatal)
- `MAX_SPREAD: float = 0.08` — module constant in filters.py
- `FilterConfig.max_spread: float = 0.08` — per-config threshold
- `run_structural_filters()` — adds check #5 (spread), renumbers ambiguity to #6
- Rejection message format: `"Spread too wide: 12.0% > 8.0%"`
- 6 new tests in `TestSpreadFilter`; all 53 filter tests pass

### Task 2: MAX_OPEN_POSITIONS Cap

- `MAX_OPEN_POSITIONS: int = 20` — module constant in paper_trader.py
- `log_buy_signal()` — updated return type to `PaperTradeLogRow | None`, queries `resolved_at IS NULL` count before insert
- Returns `None` with warning log when at/over cap; callers updated in pipeline.py and bridge.py to guard on `None`
- 4 new tests: under cap, at cap, resolved dont count, constant value; all 21 paper trader tests pass

## Verification

Full suite result: **79 passed** (test_filters.py + test_paper_trader.py + test_pipeline_v2.py)

## Deviations from Plan

None - plan executed exactly as written.

## Self-Check: PASSED

- scout/clients/clob.py: FOUND (get_spread method added)
- scout/market_data.py: FOUND (spread field + fetch)
- scout/filters.py: FOUND (MAX_SPREAD, max_spread, spread check)
- scout/paper_trader.py: FOUND (MAX_OPEN_POSITIONS, None return guard)
- Commit 5736e93: FOUND
- Commit 03c071a: FOUND
