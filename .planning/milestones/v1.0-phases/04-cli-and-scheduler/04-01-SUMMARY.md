---
phase: 04-cli-and-scheduler
plan: "01"
subsystem: cli
tags: [cli, rich, daily-pipeline, paper-trading, portfolio]
dependency_graph:
  requires: [scout.analysis.pipeline, scout.trading.executor, scout.trading.portfolio, scout.clients.gamma, scout.clients.clob]
  provides: [scout.cli.display, scout.cli.daily, scout scan, scout trade, scout update-portfolio, scout run-daily]
  affects: [scripts/scan_markets.py, scripts/run_daily.py]
tech_stack:
  added: [rich>=13.0]
  patterns: [Click subcommands, async orchestration, continue-on-failure pipeline, Rich Table/Panel output]
key_files:
  created:
    - scout/cli/display.py
    - scout/cli/daily.py
    - scripts/scan_markets.py
    - scripts/run_daily.py
  modified:
    - scout/cli/bridge.py
    - pyproject.toml
decisions:
  - "check_resolutions takes gamma_client object directly (not a callable), consistent with portfolio.py actual interface"
  - "price_fetcher in mark_to_market uses latest MarketSnapshotRow.yes_price as proxy since ClobClient needs token_id not condition_id"
  - "trade command evaluates rules with default hours_to_expiry=24 since liquidity/expiry not stored on RecommendationRow"
metrics:
  duration: "8min"
  completed_date: "2026-03-29"
  tasks_completed: 2
  files_changed: 6
---

# Phase 4 Plan 01: CLI Subcommands and Daily Pipeline Summary

One-liner: Four Click subcommands (scan, trade, update-portfolio, run-daily) wiring Gamma API, Claude analysis pipeline, paper trade executor, and portfolio manager with Rich display output.

## What Was Built

### scout/cli/display.py
Rich display module with two functions:
- `build_scan_table(results, scanned_count, filtered_count) -> Table`: Rich Table with Question/YES Price/Edge/Volume/Liquidity/Hours columns, caption showing "X found | Y scanned | Z filtered"
- `build_daily_summary(stats) -> Panel`: Rich Panel (blue border) displaying all pipeline stats with bold-red error count if errors > 0

### scout/cli/daily.py
Async daily pipeline orchestrator:
- `_get_current_balance(session)`: Reads latest PortfolioSnapshotRow, returns 200.0 if none exists
- `_persist_markets(session, markets)`: Upserts MarketRow + creates MarketSnapshotRow for each Market pydantic object, enabling `run_analysis()` to read them
- `run_daily_async()`: 4-stage pipeline with continue-on-failure; each stage wrapped in try/except, errors counted in stats dict; balance read from DB snapshot, not hardcoded

### scout/cli/bridge.py (additions)
Four new Click subcommands added to existing `cli` group:
- `scout scan [--json] [--limit N]`: Fetches Gamma markets, persists, runs analysis, displays Rich table or JSON
- `scout trade`: Queries active RecommendationRows, evaluates Kelly sizing rules, executes paper trades
- `scout update-portfolio`: Runs mark-to-market, checks resolutions, takes portfolio snapshot
- `scout run-daily`: Delegates to `run_daily_async()`, prints Rich daily summary panel

Module-level async helpers (`_scan_async`, `_update_portfolio_async`) defined before Click commands following established codebase pattern.

### scripts/scan_markets.py, scripts/run_daily.py
Thin subprocess wrappers delegating to `scout scan` and `scout run-daily` respectively.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Interface discrepancy] check_resolutions takes gamma_client object, not a callable**
- **Found during:** Task 1 (reading portfolio.py)
- **Issue:** Plan described `market_fetcher` as a callable but `PortfolioManager.check_resolutions()` takes a `gamma_client` object directly and calls `.fetch_market_by_condition()` on it
- **Fix:** Passed `gamma_client` object directly instead of wrapping it in a callable
- **Files modified:** scout/cli/daily.py, scout/cli/bridge.py

**2. [Rule 2 - Missing ClobClient token resolution] price_fetcher uses snapshot prices**
- **Found during:** Task 1 implementation
- **Issue:** `ClobClient.get_midpoint()` requires a `token_id` string but `PositionRow` stores `condition_id`; mapping condition_id -> token_id requires an additional DB lookup that wasn't in scope
- **Fix:** price_fetcher uses latest MarketSnapshotRow.yes_price as proxy price; this is accurate enough for paper trading mark-to-market
- **Files modified:** scout/cli/daily.py, scout/cli/bridge.py

## Self-Check: PASSED

All created files exist on disk. Both task commits (4cb1f1f, 71d103e) verified in git log.
