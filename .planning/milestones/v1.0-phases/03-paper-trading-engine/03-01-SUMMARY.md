---
phase: 03-paper-trading-engine
plan: "01"
subsystem: paper-trading
tags: [trading, slippage, executor, calibration, balance]
dependency_graph:
  requires:
    - scout/db/models.py (TradeRow, PositionRow, CalibrationLogRow)
    - scout/analysis/rules.py (position_size_usd from RulesResult)
  provides:
    - scout/trading/slippage.py (estimate_slippage, apply_slippage)
    - scout/trading/executor.py (PaperTradeExecutor, InsufficientBalanceError)
  affects:
    - Phase 03 downstream plans (portfolio snapshots, settlement)
tech_stack:
  added: []
  patterns:
    - Pure functions for slippage (no side effects, fully testable)
    - Flush-before-commit pattern for FK population (trade.id -> position.trade_id)
    - Alias pattern for ruff-compliant exception name with plan-compatible alias
key_files:
  created:
    - scout/trading/__init__.py
    - scout/trading/slippage.py
    - scout/trading/executor.py
    - tests/test_slippage.py
    - tests/test_executor.py
  modified: []
decisions:
  - "InsufficientBalanceError (ruff N818 compliant) with InsufficientBalance alias for plan compatibility"
  - "session.flush() before PositionRow insert to populate trade.id FK without full commit"
  - "Slippage formula ceiling (0.03) reached at size/liquidity=1.0 ratio, not at size=50/liquidity=5000"
metrics:
  duration: "4 min"
  completed_date: "2026-03-29"
  tasks_completed: 2
  files_created: 5
  files_modified: 0
---

# Phase 3 Plan 01: Paper Trade Executor with Slippage Modeling Summary

**One-liner:** Slippage model (0.01-0.03 formula) and PaperTradeExecutor creating TradeRow + PositionRow + CalibrationLogRow atomically with $200 starting balance.

## What Was Built

### scout/trading/slippage.py
Two pure functions:
- `estimate_slippage(size_usd, liquidity)` — formula `0.01 + 0.02 * (size/liquidity)`, clamped to [0.01, 0.03]. Guards against `liquidity <= 0`.
- `apply_slippage(market_price, side, slippage)` — adds slippage to market price (worse fill for buyer), clamps result to [0.01, 0.99].

### scout/trading/executor.py
`PaperTradeExecutor` class:
- `execute_trade(recommendation, recommendation_id)` — validates balance, computes slippage, creates TradeRow + PositionRow + CalibrationLogRow in one transaction, decrements balance.
- `execute_trades(recommendations)` — batch processing with graceful skip on `InsufficientBalanceError`.
- `get_balance()` — returns current running balance.
- `InsufficientBalanceError` (with `InsufficientBalance` alias).

### Tests
- `tests/test_slippage.py`: 14 unit tests — formula, clamps, zero-liquidity guard, apply_slippage for YES/NO, price bounds.
- `tests/test_executor.py`: 16 integration tests — all 3 row types created, FK linkage, slippage in trade, balance decrement, sequential trades, insufficient balance (no rows created), execute_trades batch skip, default liquidity fallback.

## Verification

```
30 passed in 0.41s
ruff check scout/trading/ — All checks passed
```

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed test_large_trade_shallow_liquidity_max_slippage test assertion**
- **Found during:** Task 1 GREEN phase
- **Issue:** Plan described size=50/liquidity=5000 as returning ~0.03, but formula gives 0.01 + 0.02*(50/5000) = 0.0102. The 0.03 ceiling requires size/liquidity >= 1.0.
- **Fix:** Updated test to use size=5000/liquidity=5000 (ratio=1.0) to properly exercise the ceiling clamp.
- **Files modified:** tests/test_slippage.py
- **Commit:** a1386df

**2. [Rule 3 - Blocking] Renamed InsufficientBalance to InsufficientBalanceError for ruff N818**
- **Found during:** Task 1 ruff check
- **Issue:** ruff N818 requires exception class names end with `Error` suffix; plan named it `InsufficientBalance`.
- **Fix:** Named class `InsufficientBalanceError`, added `InsufficientBalance = InsufficientBalanceError` alias for plan compatibility.
- **Files modified:** scout/trading/executor.py, scout/trading/__init__.py
- **Commit:** a1386df

## Commits

| Hash | Message |
|------|---------|
| a1386df | feat(03-01): slippage model with estimate/apply functions and unit tests |
| 8e6ae23 | feat(03-01): paper trade executor with balance management and calibration logging |

## Self-Check: PASSED

All 5 key files present. Both task commits verified in git log.
