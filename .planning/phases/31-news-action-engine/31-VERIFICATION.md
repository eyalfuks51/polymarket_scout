---
phase: 31-news-action-engine
verified: 2026-04-08T00:00:00Z
status: passed
score: 12/12 must-haves verified
re_verification: false
gaps: []
human_verification:
  - test: "Run scout reeval-news <real_condition_id> --dry-run"
    expected: "News check triggers, Bear/Bull mini-debate runs, action printed; no DB writes"
    why_human: "Requires a live open paper trade in the DB and Claude CLI available — can't verify LLM calls programmatically"
  - test: "Run scout paper-digest --compare-exit after creating at least one early-exit trade"
    expected: "Rich Table shows early-exit row with non-zero count, avg P&L, win rate"
    why_human: "Requires seeded early-exit rows in the DB; correctness depends on live data"
---

# Phase 31: News Action Engine Verification Report

**Phase Goal:** System takes informed actions (HOLD/ADD/EXIT) when news materially shifts a position's fair value
**Verified:** 2026-04-08
**Status:** PASSED
**Re-verification:** No — initial verification

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | ReEvalResult dataclass exists with all 15 required fields | VERIFIED | `scout/news_reeval.py` lines 91-127; all fields confirmed by source read |
| 2 | Action determined deterministically: ADD/EXIT at strict >5pp, EXIT when spread < 3pp or None | VERIFIED | `_compute_action()` lines 135-183; 9 unit tests pass (9/9) |
| 3 | spread=None is fail-closed: produces EXIT (news_stop_loss) | VERIFIED | Lines 155-161; test `test_compute_action_exit_spread_none` passes |
| 4 | reeval_on_news() calls Bear and Bull agents in parallel via asyncio.gather() | VERIFIED | Lines 323-325: `await asyncio.gather(asyncio.to_thread(...bear...), asyncio.to_thread(...bull...))` |
| 5 | All threshold logic is unit-testable without LLM calls | VERIFIED | `tests/test_news_reeval.py` — 9 pure-Python tests, 9/9 pass |
| 6 | When action is ADD, new PaperTradeLogRow inserted at current_price | VERIFIED | `execute_reeval_action()` lines 407-435: `session.add(new_trade)` with `session.flush()` |
| 7 | When action is EXIT, existing trade marked early_exit=True, exit_reason set, pnl computed | VERIFIED | Lines 442-473: `existing.early_exit = True`, `existing.exit_reason`, `existing.pnl` |
| 8 | Telegram alert sent for ADD and EXIT with required fields | VERIFIED | `format_news_action_alert()` lines 234-272; `send_news_action_alert()` lines 274-301; both substantive |
| 9 | scout reeval-news <market_id> CLI command exists with --dry-run | VERIFIED | Click test runner output confirms usage, --dry-run flag, market_id argument |
| 10 | scout paper-digest --compare-exit shows avg P&L comparison | VERIFIED | Click test runner output confirms --compare-exit flag; `_compare_exit_pnl()` lines 1233-1293 queries two groups |
| 11 | PaperTradeLogRow has early_exit, exit_reason, exit_price columns | VERIFIED | `scout/db/models.py` lines 216-218; import check confirms columns present |
| 12 | DB migration runs on startup via engine.py | VERIFIED | `_migrate_paper_trade_logs_early_exit()` in engine.py, called at startup line 122 |

**Score:** 12/12 truths verified

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `scout/news_reeval.py` | ReEvalResult + _compute_action() + reeval_on_news() + execute_reeval_action() | VERIFIED | 475 lines, all four exports present and substantive |
| `tests/test_news_reeval.py` | 9 unit tests for _compute_action() threshold logic | VERIFIED | 79 lines, 9 tests, all pass |
| `scout/db/models.py` | PaperTradeLogRow with early_exit, exit_reason, exit_price | VERIFIED | Lines 216-218, nullable Boolean/String/Float with default=None |
| `scout/db/engine.py` | _migrate_paper_trade_logs_early_exit() migration | VERIFIED | Lines 90-124; uses SQLAlchemy Inspector pattern; runs on every startup |
| `scout/notifications/telegram.py` | format_news_action_alert() + send_news_action_alert() | VERIFIED | Lines 234-301; formatter returns HTML string; send method is async, non-fatal |
| `scout/cli/bridge.py` | reeval-news command + paper-digest --compare-exit | VERIFIED | Lines 1542-1627 (reeval-news) + 1233-1293 (_compare_exit_pnl) + 1296-1325 (paper-digest) |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `reeval_on_news()` | Bear + Bull Claude Sonnet CLI subprocess | `asyncio.gather(asyncio.to_thread(_call_agent,...))` x2 | WIRED | Lines 323-325 call both agents in parallel |
| `_compute_action()` | ReEvalResult.action | Pure Python threshold logic | WIRED | Lines 172-183; result returned and used at line 341 |
| `bridge.py reeval_news command` | `reeval_on_news()` then `execute_reeval_action()` | `asyncio.run(_reeval_news_async(...))` | WIRED | Lines 1557, 1599, 1617 |
| `execute_reeval_action()` | PaperTradeLogRow | `session.add()` for ADD, `early_exit=True` for EXIT | WIRED | Lines 420-435 (ADD) and 460-473 (EXIT) |
| `bridge.py paper_digest --compare-exit` | SQLite early_exit=True vs resolved_at IS NOT NULL | `_compare_exit_pnl(session)` via SQLAlchemy | WIRED | Lines 1324-1325 call helper; queries both groups lines 1241-1258 |

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|------------|-------------|--------|----------|
| REEVAL-01 | 31-02 | `scout reeval-news <market_id>` CLI command | SATISFIED | `@cli.command("reeval-news")` with market_id argument, full pipeline wired |
| REEVAL-02 | 31-01 | Bear/Bull mini-debate → ReEvalResult(original_fv, updated_fv, delta_pp, action, reasoning) | SATISFIED | `reeval_on_news()` runs parallel agents, produces populated ReEvalResult |
| REEVAL-03 | 31-01 | ADD if delta>+5pp toward; EXIT if delta>+5pp against or spread<3pp; HOLD otherwise | SATISFIED | `_compute_action()` implements exactly this; 9 tests verify all cases |
| REEVAL-04 | 31-02 | ADD action logs new paper trade at current market price | SATISFIED | `execute_reeval_action()` inserts new PaperTradeLogRow at `entry_price = existing.current_price or market_price_at_signal` |
| REEVAL-05 | 31-02 | EXIT marks trade as early_exit with exit_reason and computed realized P&L | SATISFIED | `existing.early_exit=True`, `existing.exit_reason`, pnl computed from price movement |
| REEVAL-06 | 31-02 | Telegram alert for ADD/EXIT with required fields | SATISFIED | `format_news_action_alert()` includes market question, original/updated fv, delta, action, reasoning; `send_news_action_alert()` sends it |
| REEVAL-07 | 31-02 | Compare avg P&L of early-exit vs hold-to-resolution via CLI | SATISFIED | `scout paper-digest --compare-exit` calls `_compare_exit_pnl()` showing Rich Table with count, avg P&L, win rate per strategy |

No orphaned requirements. All 7 REEVAL IDs are claimed by Phase 31 plans and are implemented.

### Anti-Patterns Found

None detected. Scanned `scout/news_reeval.py`, `tests/test_news_reeval.py`, and modified sections of `scout/notifications/telegram.py` and `scout/cli/bridge.py`. No TODOs, FIXMEs, placeholder returns, or stub handlers found.

### Human Verification Required

#### 1. Full reeval-news pipeline end-to-end

**Test:** With an open paper trade in the DB, run `scout reeval-news <condition_id> --dry-run`
**Expected:** News check runs, if material news found the Bear/Bull debate runs and prints action + fair values + delta + reasoning. No DB writes.
**Why human:** Requires live Claude CLI subprocess and a real condition_id in the DB. The LLM response parsing path (`_parse_agent_response`) and JSON extraction can only be exercised with live API calls.

#### 2. paper-digest --compare-exit with seeded data

**Test:** After at least one early-exit trade exists (early_exit=True, pnl set), run `scout paper-digest --compare-exit`
**Expected:** Rich Table displays two rows — "Early Exit (news)" and "Hold to Resolution" — with correct counts, avg P&L, and win rates
**Why human:** Cannot verify Rich Table rendering or correct aggregation without seeded data in the SQLite DB.

### Gaps Summary

No gaps. All 12 must-have truths are verified at all three levels (exists, substantive, wired). All 7 requirement IDs are fully satisfied. The automated test suite passes 9/9 tests. CLI commands expose the correct interfaces. The DB migration runs on startup. The Telegram formatter produces correct HTML output.

---

_Verified: 2026-04-08_
_Verifier: Claude (gsd-verifier)_
