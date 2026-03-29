---
phase: 03-paper-trading-engine
plan: "02"
subsystem: paper-trading
tags: [trading, portfolio, mark-to-market, settlement, calibration, pnl, snapshots]
dependency_graph:
  requires:
    - scout/trading/executor.py (PaperTradeExecutor, TradeRow/PositionRow/CalibrationLogRow creation)
    - scout/db/models.py (PositionRow, PortfolioSnapshotRow, CalibrationLogRow)
    - scout/clients/clob.py (get_midpoint for price_fetcher injection)
    - scout/clients/gamma.py (fetch_market_by_condition for resolution detection)
  provides:
    - scout/trading/portfolio.py (PortfolioManager: mark_to_market, settle_market, check_resolutions, take_snapshot)
    - scout/trading/calibration.py (CalibrationTracker: fill_outcome, compute_buckets; CalibrationBucket dataclass)
  affects:
    - Phase 03 downstream (orchestration plan wires PortfolioManager into daily run loop)
    - Phase 06 FastAPI (portfolio snapshots serve /api/portfolio/history endpoint)
tech_stack:
  added: []
  patterns:
    - Async price_fetcher callable injection (testable without real API calls)
    - win/loss encoding: current_price=1.0 for win, 0.0 for loss in closed positions
    - 10-point probability bucket grouping with clamp(ai_probability//10*10, 90) for 100 edge case
    - Timezone-aware _utcnow using datetime.UTC (ruff UP017 compliant)
key_files:
  created:
    - scout/trading/portfolio.py
    - scout/trading/calibration.py
    - tests/test_portfolio.py
    - tests/test_calibration.py
  modified:
    - scout/trading/__init__.py
decisions:
  - "price_fetcher callable injection in mark_to_market avoids hard coupling to ClobClient, enabling full mock testing"
  - "win/loss encoding via current_price field (1.0=win, 0.0=loss) for closed positions enables win_rate in take_snapshot without schema changes"
  - "CalibrationBucket calibration_error uses avg_predicted/100 - avg_actual (positive=overconfident, negative=underconfident)"
  - "fill_outcome only updates NULL actual_outcome rows to prevent double-filling on repeated calls"
metrics:
  duration: "6 min"
  completed_date: "2026-03-29"
  tasks_completed: 2
  files_created: 4
  files_modified: 1
---

# Phase 3 Plan 02: Portfolio Manager and Calibration Tracker Summary

**One-liner:** Mark-to-market position refresh (injectable price_fetcher), market settlement with win/loss payout P&L, portfolio snapshots with ROI/win_rate, and calibration bucket metrics via CalibrationTracker.fill_outcome + compute_buckets.

## What Was Built

### scout/trading/portfolio.py

`PortfolioManager` class with four methods:

- `mark_to_market(price_fetcher)` — queries all open PositionRows, calls async `price_fetcher(condition_id)` for each, updates `current_price` and `unrealized_pnl`. YES side: `(current-entry)*shares`; NO side: `(entry-current)*shares`. Returns count updated.

- `settle_market(condition_id, winning_outcome)` — closes all open positions for a condition_id. Winning side (side == winning_outcome): `payout = shares * 1.0`; losing side: `payout = 0`. Sets `status="closed"`, `closed_at=utcnow`, `unrealized_pnl=0`, `current_price=1.0/0.0` (win/loss encoding). Increments `self.balance` by payout. Returns `(total_realized_pnl, count)`.

- `check_resolutions(gamma_client)` — gets unique condition_ids from open positions, calls `gamma_client.fetch_market_by_condition(condition_id)` for each. If `market.active=False`: calls `settle_market`, then calls `self.calibration_tracker.fill_outcome(condition_id, outcome_float, utcnow)` where `outcome_float = 1.0 if winning_outcome=="YES" else 0.0`. Returns list of `(condition_id, realized_pnl)`.

- `take_snapshot()` — sums unrealized P&L from open positions; derives realized P&L from closed positions using win/loss encoding `(current_price * shares - size_usd)`; computes `roi = (balance + unrealized - starting) / starting`; computes `win_rate = wins / total_closed`. Persists and returns `PortfolioSnapshotRow`.

### scout/trading/calibration.py

`CalibrationTracker` class with:

- `fill_outcome(condition_id, actual_outcome, resolved_at)` — updates all `CalibrationLogRow` entries where `actual_outcome IS NULL` for the given condition_id. Sets `actual_outcome` and `resolved_at`. Returns count updated.

- `compute_buckets()` — queries all resolved `CalibrationLogRow` entries, groups by `floor(ai_probability/10)*10` bucket (clamped to 90 for 100), computes per-bucket `avg_predicted`, `avg_actual`, `calibration_error = avg_predicted/100 - avg_actual`. Returns sorted list of `CalibrationBucket` dataclass instances. Empty buckets omitted.

`CalibrationBucket` dataclass: `label` (e.g. "60-70"), `count`, `avg_predicted`, `avg_actual`, `calibration_error`.

### Tests

- `tests/test_portfolio.py`: 19 tests — mark_to_market YES/NO P&L formulas, skip closed, multiple positions; settle_market win/loss/mixed/empty; take_snapshot empty/ROI/win_rate/persist; check_resolutions settlement, fill_outcome wiring, active skip, NO resolution.

- `tests/test_calibration.py`: 16 tests — fill_outcome YES/NO, count, no-overwrite, cross-condition isolation; compute_buckets empty, single, over/under-confident, multiple buckets, averaging, sorted, 100-to-90 edge, calibration_error formula.

## Verification

```
65 passed in 0.57s (test_slippage + test_executor + test_portfolio + test_calibration)
ruff check scout/trading/ — All checks passed
```

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed test_settle_market_mixed_positions duplicate market insert**
- **Found during:** Task 1 GREEN phase
- **Issue:** `_seed_position` helper unconditionally inserts a `MarketRow`, but the second position call for the same `condition_id` caused `UNIQUE constraint failed: markets.condition_id`.
- **Fix:** Replaced the helper call for the second position with inline TradeRow+PositionRow inserts that skip market re-insertion.
- **Files modified:** tests/test_portfolio.py
- **Commit:** 36fabc7

**2. [Rule 1 - Bug] Fixed timezone comparison in test_fill_outcome_updates_null_rows**
- **Found during:** Task 2 GREEN phase
- **Issue:** SQLite's DateTime column strips timezone info on round-trip; asserting `row.resolved_at == _NOW` (tz-aware) failed.
- **Fix:** Compare with `.replace(tzinfo=None)` on both sides for SQLite compatibility.
- **Files modified:** tests/test_calibration.py
- **Commit:** dbebe4c

**3. [Rule 2 - Ruff] Auto-fixed two ruff issues in portfolio.py**
- **Found during:** Task 1 ruff check
- **Issue:** UP017 (`datetime.timezone.utc` → `datetime.UTC`) and UP037 (quoted type annotation `"CalibrationTracker"` → unquoted via `TYPE_CHECKING` import).
- **Fix:** `py -m ruff check --fix` applied both auto-fixes.
- **Files modified:** scout/trading/portfolio.py
- **Commit:** 36fabc7

## Commits

| Hash | Message |
|------|---------|
| 5cb2ba6 | test(03-02): add failing tests for PortfolioManager |
| 36fabc7 | feat(03-02): portfolio manager with mark-to-market and settlement |
| dbebe4c | test(03-02): add failing tests for CalibrationTracker |
| fe4edb3 | feat(03-02): calibration tracker with outcome filling and bucket metrics |

## Self-Check: PASSED
