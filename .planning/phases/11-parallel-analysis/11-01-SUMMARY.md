---
phase: 11-parallel-analysis
plan: 01
subsystem: analysis
tags: [asyncio, semaphore, concurrency, subprocess, pipeline]

requires:
  - phase: 10-production-fixes
    provides: "Stable pipeline with edge calculation, all_analyzed tracking, and price de-anchoring"
provides:
  - "Semaphore-gated concurrent Tier 1 analysis (asyncio.gather)"
  - "SCOUT_MAX_PARALLEL env var for concurrency control (default 3)"
  - "Subprocess lifecycle management with kill-on-cancel via Popen"
affects: [12-whale-tracker, 13-dashboard-enhancements]

tech-stack:
  added: []
  patterns: ["asyncio.Semaphore for concurrency limiting", "Popen with kill-on-cancel for subprocess lifecycle"]

key-files:
  created: []
  modified:
    - "scout/analysis/pipeline.py"
    - "scout/analysis/claude_runner.py"
    - "tests/test_pipeline.py"
    - "tests/test_claude_runner.py"

key-decisions:
  - "SCOUT_MAX_PARALLEL as env var (not RulesConfig) since it is an operational tuning knob"
  - "Popen replaces subprocess.run for kill-on-cancel support in concurrent context"
  - "Tier 1 errors isolated per-candidate via try/except inside semaphore"

patterns-established:
  - "Semaphore-gated gather: create tasks with shared semaphore, gather with return_exceptions=True, filter results"
  - "Subprocess lifecycle: Popen + communicate with timeout, kill on TimeoutExpired and CancelledError"

requirements-completed: [PERF-01]

duration: 7min
completed: 2026-03-30
---

# Phase 11 Plan 01: Parallel Tier 1 Analysis Summary

**Semaphore-gated concurrent Tier 1 analysis via asyncio.gather with configurable SCOUT_MAX_PARALLEL and Popen kill-on-cancel subprocess lifecycle**

## Performance

- **Duration:** 7 min
- **Started:** 2026-03-30T07:37:06Z
- **Completed:** 2026-03-30T07:44:23Z
- **Tasks:** 1 (TDD: RED + GREEN)
- **Files modified:** 4

## Accomplishments
- Tier 1 loop parallelized with asyncio.Semaphore + asyncio.gather, reducing wall-clock time from O(n) to O(n/3) for default concurrency
- SCOUT_MAX_PARALLEL env var controls concurrent Tier 1 tasks (default 3, set to 1 for sequential debug mode)
- ClaudeRunner.invoke() refactored from subprocess.run to Popen with explicit kill-on-cancel and kill-on-timeout to prevent orphaned processes
- 6 new parallel tests covering concurrency limit, sequential mode, result correctness, fault isolation, and env var configuration

## Task Commits

Each task was committed atomically:

1. **Task 1 RED: Add failing tests for parallel Tier 1** - `886dee4` (test)
2. **Task 1 GREEN: Parallelize Tier 1 with Semaphore + Popen lifecycle** - `4db68f3` (feat)

## Files Created/Modified
- `scout/analysis/pipeline.py` - Added _analyze_tier1() method, asyncio.Semaphore concurrency, SCOUT_MAX_PARALLEL config
- `scout/analysis/claude_runner.py` - Refactored invoke() to use Popen with kill-on-cancel and kill-on-timeout
- `tests/test_pipeline.py` - 6 new TestParallelTier1 tests for concurrency behavior
- `tests/test_claude_runner.py` - Updated all subprocess mocks from subprocess.run to subprocess.Popen

## Decisions Made
- SCOUT_MAX_PARALLEL as env var (not RulesConfig) — matches SCOUT_MAX_TIER2 pattern, operational tuning knob not a trading rule
- Popen replaces subprocess.run — enables kill-on-cancel which is critical for concurrent execution (multiple subprocesses must be cleanable)
- Fault isolation via try/except inside semaphore — one failing Tier 1 call does not block or crash others

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Updated claude_runner test mocks for Popen**
- **Found during:** Task 1 GREEN (implementation)
- **Issue:** Existing test_claude_runner.py tests patched subprocess.run which no longer exists in invoke()
- **Fix:** Created _make_mock_popen() helper, updated all test patches to use subprocess.Popen
- **Files modified:** tests/test_claude_runner.py
- **Verification:** All 23 claude_runner tests pass
- **Committed in:** 4db68f3 (part of GREEN commit)

---

**Total deviations:** 1 auto-fixed (1 blocking)
**Impact on plan:** Necessary update to keep existing tests working with refactored subprocess API. No scope creep.

## Issues Encountered
- Pre-existing test failure in tests/test_rules.py::TestEdgeRule::test_edge_below_min_fails — confirmed pre-existing (fails on stashed code too). Logged to deferred-items.md. Not related to phase 11 changes.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- Parallel analysis infrastructure complete and tested
- Phase 12 (Whale Tracker) can proceed independently — no dependency on parallel changes
- Phase 13 (Dashboard) can use all_analyzed data from parallel pipeline

---
*Phase: 11-parallel-analysis*
*Completed: 2026-03-30*
