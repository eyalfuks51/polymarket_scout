---
phase: 16-fair-value-engine
plan: "01"
subsystem: analysis
tags: [fair-value, calibration, base-rates, edge-calculation, dataclass, tdd]

# Dependency graph
requires:
  - phase: 15-historical-base-rates
    provides: get_base_rate(price) returning (yes_rate, sample_count) from calibration DB
provides:
  - FairValueResult dataclass with fair_value, base_rate, llm_adjustment, edge, edge_sufficient, confidence_note
  - compute_fair_value(market_price, llm_adjustment, db_path, conn) -> FairValueResult
  - CLI entry point: py -m scout.fair_value <condition_id>
affects: [17-context-aggregation, 18-adversarial-debate, 19-pipeline-integration]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "@dataclass for v2.0 internal types (not Pydantic)"
    - "patch scout.fair_value.get_base_rate in tests to avoid DB dependency"
    - "TDD: RED commit (failing tests) -> GREEN commit (implementation)"

key-files:
  created:
    - scout/fair_value.py
    - tests/test_fair_value.py
  modified: []

key-decisions:
  - "FairValueResult uses @dataclass per project convention (Pydantic reserved for API models)"
  - "llm_adjustment=None treated as 0.0 — Phase 17 context not yet built"
  - "edge_sufficient uses abs(edge) >= 0.03 — both positive and negative edges qualify at 3pp"

patterns-established:
  - "Clamp pattern: raw_adj = max(-MAX, min(MAX, input)); result = max(MIN, min(MAX, base + raw_adj))"
  - "Confidence note always present: either sample count + bucket label, or fallback warning"
  - "DB-independent tests via unittest.mock patch on get_base_rate"

requirements-completed: [CAL-03, CAL-04, CAL-05]

# Metrics
duration: 15min
completed: 2026-03-31
---

# Phase 16 Plan 01: Fair Value Engine Summary

**FairValueResult dataclass + compute_fair_value() with empirical base rates, +-10pp LLM adjustment clamping, [0.05, 0.95] output clamping, and 3pp edge threshold — fully TDD'd with patched get_base_rate**

## Performance

- **Duration:** 15 min
- **Started:** 2026-03-31T12:36:25Z
- **Completed:** 2026-03-31T12:51:00Z
- **Tasks:** 2
- **Files modified:** 2

## Accomplishments

- FairValueResult @dataclass with 6 fields (fair_value, base_rate, llm_adjustment, edge, edge_sufficient, confidence_note)
- compute_fair_value() implementing CAL-03 (LLM adjustment clamping), CAL-04 (edge + threshold), CAL-05 (base rate + confidence note + fallback)
- 21 TDD tests covering all computation paths with patched get_base_rate (no DB dependency)
- CLI entry point via argparse + Rich panel output for `py -m scout.fair_value <condition_id>`

## Task Commits

Each task was committed atomically:

1. **Task 1 RED: Failing tests** - `c936fc5` (test)
2. **Task 1 GREEN: Implementation + lint fixes** - `a6d1e46` (feat)
3. **Task 2: CLI verification** - No separate commit needed (CLI was implemented as part of Task 1 GREEN; Task 2 was verification only)

_Note: TDD tasks have separate RED and GREEN commits per TDD protocol_

## Files Created/Modified

- `scout/fair_value.py` - FairValueResult dataclass, compute_fair_value(), CLI __main__ block
- `tests/test_fair_value.py` - 21 tests across 6 test classes covering all computation paths

## Decisions Made

- llm_adjustment=None treated as 0.0 (Phase 17 context aggregation not yet built — clean handoff point)
- edge_sufficient uses abs(edge) for symmetry: negative edge (market overpriced) qualifies at same threshold as positive
- Confidence note always present — no silent failures; fallback warning includes the market_price used as fallback

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

Minor: ruff E501 (line too long) in both files, fixed inline. Import sort (I001) auto-fixed by `ruff --fix`. All issues resolved before GREEN commit.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Phase 17 (context aggregation) can call `compute_fair_value(market_price, llm_adjustment=<float>)` with the LLM-generated adjustment
- Phase 18 (adversarial debate) consumes FairValueResult via the edge and confidence fields
- Phase 19 (pipeline integration) connects MarketData -> compute_fair_value -> FairValueResult -> debate -> trade signal

---
*Phase: 16-fair-value-engine*
*Completed: 2026-03-31*
