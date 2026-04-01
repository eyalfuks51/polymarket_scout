---
phase: 21-bridge-wiring-fixes
verified: 2026-04-01T08:00:00Z
status: passed
score: 4/4 must-haves verified
re_verification: false
---

# Phase 21: Bridge Wiring Fixes Verification Report

**Phase Goal:** Close audit gaps by wiring base-rates CLI into unified entrypoint and adding paper trade logging to the analyze path
**Verified:** 2026-04-01T08:00:00Z
**Status:** passed
**Re-verification:** No -- initial verification

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | User can run `scout base-rates collect` from unified CLI and have it invoke the collector | VERIFIED | `base_rates_cli` imported at line 29, registered via `cli.add_command(base_rates_cli, "base-rates")` at line 616; test `test_base_rates_collect_invocable` confirms CLI runner exit code 0 |
| 2 | User can run `scout base-rates show` from unified CLI and see calibration table | VERIFIED | Same registration; test `test_base_rates_show_invocable` confirms CLI runner exit code 0 |
| 3 | Running `scout analyze <url>` on a BUY market auto-logs a paper trade to paper_trade_logs | VERIFIED | Lines 363-378 in bridge.py contain `log_buy_signal` call inside `if debate.recommendation in ("BUY_YES", "BUY_NO")` block, non-fatal pattern with try/except; test `test_analyze_buy_signal_logs_paper_trade` asserts call; test `test_analyze_skip_signal_no_paper_trade` asserts no call for SKIP |
| 4 | All existing tests pass without regression | VERIFIED | Summary reports 477 non-pre-existing tests pass; 6 new tests added covering all wiring paths |

**Score:** 4/4 truths verified

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `scout/cli/bridge.py` | base_rates_cli registered + paper trade logging in _analyze_async | VERIFIED | Import at line 29, `cli.add_command` at line 616, paper trade block at lines 363-378 |
| `tests/test_bridge.py` | Integration tests for both wiring paths | VERIFIED | TestBaseRatesCLIRegistered (3 tests) + TestAnalyzePaperTradeLogging (3 tests) = 6 new tests |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| scout/cli/bridge.py | scout.base_rates.base_rates_cli | `cli.add_command()` | WIRED | Import at line 29, registration at line 616; `base_rates_cli` defined at base_rates.py:758 |
| scout/cli/bridge.py (_analyze_async) | scout.paper_trader.log_buy_signal | function-level import + call after BUY signal | WIRED | Import at line 366, call at line 370 with `_log_buy(pt_session, report)`; source function at paper_trader.py:47 |

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|------------|-------------|--------|----------|
| CAL-01 | 21-01 | User can collect historical resolution data for resolved politics/geopolitics markets | SATISFIED | `scout base-rates collect` now reachable from unified CLI via registered subgroup |
| CAL-02 | 21-01 | User can view calibration table showing actual resolution rates by price bucket | SATISFIED | `scout base-rates show` now reachable from unified CLI via registered subgroup |
| TRADE-01 | 21-01 | All BUY signals are automatically logged to SQLite | SATISFIED | Paper trade logging added in _analyze_async (lines 363-378), matching existing scan path pattern in pipeline.py |

No orphaned requirements found -- REQUIREMENTS.md maps CAL-01, CAL-02, TRADE-01 to Phase 21, all accounted for.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| scout/cli/bridge.py | 53 | "Currently a placeholder" comment | Info | Pre-existing from early phase, refers to binary token filtering deferred to Phase 3; not phase 21 work |

No blocker or warning-level anti-patterns found in phase 21 changes.

### Human Verification Required

None required. All wiring can be verified programmatically through import checks, grep patterns, and test assertions. The CLI registration and paper trade logging paths are fully testable without manual intervention.

### Gaps Summary

No gaps found. Both wiring changes (base-rates CLI registration and paper trade auto-logging) are substantive, properly connected, non-fatal, and covered by integration tests. All three requirement IDs (CAL-01, CAL-02, TRADE-01) are satisfied.

---

_Verified: 2026-04-01T08:00:00Z_
_Verifier: Claude (gsd-verifier)_
