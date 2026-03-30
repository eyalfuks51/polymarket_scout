---
phase: 02-analysis-pipeline
plan: "02"
subsystem: analysis
tags: [httpx, sqlalchemy, whale-tracking, composite-score, async, tdd]

# Dependency graph
requires:
  - phase: 01-foundation
    provides: WhaleTradeRow ORM model, with_retry decorator, SQLAlchemy session infrastructure

provides:
  - WhaleTracker: async fetch + aggregate + persist of $10K+ trades from data-api.polymarket.com
  - WhaleSignal dataclass: per-direction unique wallet counts, alignment flag, total volume
  - compute_composite_score: weighted edge + confidence + whale alignment ranking formula
  - CompositeScore dataclass: per-component and total ranking score

affects: [03-paper-trading, 04-scheduler, pipeline-orchestration]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "TDD: failing tests written first, implementation second, lint clean before commit"
    - "WhaleTracker owns its httpx.AsyncClient when none provided; caller may inject one"
    - "Client-side timestamp filter in ms (float conversion from Data API string field)"
    - "Unique wallets per direction via set deduplication on proxyWallet"

key-files:
  created:
    - scout/analysis/__init__.py
    - scout/analysis/whale.py
    - scout/analysis/composite.py
    - tests/test_whale.py
    - tests/test_composite.py
  modified: []

key-decisions:
  - "Data API endpoint is data-api.polymarket.com/trades (not CLOB API); no auth required"
  - "BUY side maps to YES, SELL to NO for whale direction labelling"
  - "Timestamp filter is client-side in milliseconds (Data API returns string timestamps)"
  - "persist_whale_trades takes explicit condition_id arg (not derived from trade dict)"
  - "Whale component is 0.5 when aligned but no recommended_side provided (conservative)"

patterns-established:
  - "Inject httpx.AsyncClient for testability; tracker creates its own when none given"
  - "Aggregate on unique proxyWallet+side sets, not raw trade counts"
  - "Edge normalization divisor 0.20 — 20% edge = 1.0 component score"

requirements-completed: [WHALE-01, WHALE-02, WHALE-03]

# Metrics
duration: 18min
completed: 2026-03-28
---

# Phase 2 Plan 02: Whale Tracker and Composite Scorer Summary

**Async whale tracker fetching $10K+ trades from data-api.polymarket.com with unique-wallet direction alignment, plus configurable weighted composite scorer (edge 50%, confidence 30%, whale 20%)**

## Performance

- **Duration:** 18 min
- **Started:** 2026-03-28T21:10:00Z
- **Completed:** 2026-03-28T21:28:00Z
- **Tasks:** 2
- **Files modified:** 5

## Accomplishments

- WhaleTracker fetches from correct Data API endpoint with filterType=CASH&filterAmount; client-side 24h lookback window filters stale trades
- Unique-wallet aggregation via set deduplication on proxyWallet; aligned when either side reaches min_whale_count (default 2)
- Composite scorer normalises edge against 0.20 divisor (capped at 1.0), maps confidence via CONFIDENCE_MAP, awards full/partial/zero whale bonus by direction match

## Task Commits

Each task was committed atomically:

1. **Task 1: Whale tracker with Data API integration** - `ec5c171` (feat)
2. **Task 2: Composite score calculation** - `2f7a4bc` (feat)

**Plan metadata:** TBD (docs: complete plan)

_Note: TDD tasks have implicit test-then-implement cycles within each commit_

## Files Created/Modified

- `scout/analysis/__init__.py` - Package init for analysis subpackage
- `scout/analysis/whale.py` - WhaleSignal dataclass, WhaleTracker class with fetch/aggregate/persist/get_signal
- `scout/analysis/composite.py` - CompositeScore dataclass, DEFAULT_WEIGHTS, CONFIDENCE_MAP, compute_composite_score function
- `tests/test_whale.py` - 15 unit tests covering alignment, filtering, HTTP params, persistence, and get_signal
- `tests/test_composite.py` - 22 unit tests covering each component, weighted total, custom weights, and constant values

## Decisions Made

- Data API endpoint `data-api.polymarket.com/trades` is public (no auth); filterType=CASH and filterAmount are server-side filters, timestamp is client-side
- Timestamps are returned as string milliseconds by the Data API; conversion uses `float()` for safety
- `persist_whale_trades` takes an explicit `condition_id` parameter because trade dicts do not contain a condition_id field
- Whale component falls back to 0.5 (partial credit) when whale is aligned but `recommended_side` is None — conservative rather than zero
- `BUY` side maps to `YES` and `SELL` to `NO` for consistency with the rest of the pipeline

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

- `ruff` flagged unused `dataclasses.field` import and `datetime.timezone.utc` (should be `datetime.UTC`); both fixed inline before commit. No functional impact.

## User Setup Required

None - no external service configuration required. Data API is public.

## Next Phase Readiness

- `WhaleSignal` and `WhaleTracker` are ready for import by the orchestration pipeline in Phase 4
- `compute_composite_score` is ready for use after AI recommendations are generated (Phase 2 Plan 01 or Plan 03)
- No blockers; all 37 tests pass, lint clean

---
*Phase: 02-analysis-pipeline*
*Completed: 2026-03-28*
