---
phase: 32-news-velocity-scheduler
verified: 2026-04-08T17:00:00Z
status: passed
score: 4/4 must-haves verified
re_verification: false
---

# Phase 32: News Velocity Scheduler Verification Report

**Phase Goal:** News detection and re-evaluation run automatically every 15 min during trading hours with cost controls
**Verified:** 2026-04-08T17:00:00Z
**Status:** PASSED
**Re-verification:** No — initial verification

---

## Goal Achievement

### Observable Truths

| #  | Truth                                                                                                   | Status     | Evidence                                                                                                         |
|----|---------------------------------------------------------------------------------------------------------|------------|------------------------------------------------------------------------------------------------------------------|
| 1  | User can start `scout news-daemon` and have news checks fire every 15 min between 08:00 and 22:00       | VERIFIED   | `@cli.command("news-daemon")` at bridge.py:1630; `scheduler.add_job(..., "interval", minutes=15)` at daemon:161 |
| 2  | Daemon automatically calls news_checker then news_reeval for each material event — no manual step       | VERIFIED   | `_run_news_cycle_async` calls `check_news_for_trade` then `reeval_on_news` + `execute_reeval_action` per trade   |
| 3  | When hourly API cap is reached mid-run, remaining markets are skipped and a cutoff message is logged    | VERIFIED   | `BudgetExhausted` caught in per-trade loop at daemon:131; `logger.warning("COST CAP: ...")` at daemon:133        |
| 4  | Stopping daemon (Ctrl-C or process kill) exits cleanly without orphaned scheduler jobs                  | VERIFIED   | `except (KeyboardInterrupt, SystemExit)` at daemon:167; `scheduler.shutdown(wait=False)` in finally at daemon:170 |

**Score:** 4/4 truths verified

---

### Required Artifacts

| Artifact                      | Expected                                                         | Status   | Details                                                                                      |
|-------------------------------|------------------------------------------------------------------|----------|----------------------------------------------------------------------------------------------|
| `scout/news_daemon.py`        | APScheduler BlockingScheduler daemon with 15-min interval job    | VERIFIED | 172 lines; `run_daemon`, `_is_trading_hours`, `_run_news_cycle`, `_run_news_cycle_async` all present and substantive |
| `scout/news_daemon.py`        | `HourlyCostBudget` class with `BudgetExhausted` exception        | VERIFIED | `class HourlyCostBudget` at line 28; `class BudgetExhausted` at line 24; `_budget` singleton at line 67 |
| `scout/cli/bridge.py`         | `news-daemon` CLI command wired to `run_daemon()`                | VERIFIED | `@cli.command("news-daemon")` at line 1630; `from scout.news_daemon import run_daemon` + `run_daemon()` call |
| `tests/test_news_daemon.py`   | 5 TDD unit tests for HourlyCostBudget behaviors                  | VERIFIED | 5 test methods present; all 5 pass (`pytest tests/test_news_daemon.py -x -q` → 5 passed in 0.36s) |

---

### Key Link Verification

| From                                  | To                          | Via                                              | Status   | Details                                                              |
|---------------------------------------|-----------------------------|--------------------------------------------------|----------|----------------------------------------------------------------------|
| `scout/cli/bridge.py`                 | `scout/news_daemon.py`      | `from scout.news_daemon import run_daemon`       | WIRED    | Lazy import at bridge.py:1633; `run_daemon()` called at line 1635    |
| `scout/news_daemon.py _run_news_cycle_async` | `scout/news_checker.py` | `check_news_for_trade(trade)`               | WIRED    | Lazy import at daemon:91; called per-trade at daemon:105             |
| `scout/news_daemon.py _run_news_cycle_async` | `scout/news_reeval.py` | `reeval_on_news` + `execute_reeval_action`  | WIRED    | Lazy import at daemon:92; called at daemon:120 and daemon:127        |
| `scout/news_daemon.py _run_news_cycle_async` | `HourlyCostBudget`  | `_budget.charge()` raises `BudgetExhausted`     | WIRED    | `_budget.charge(1)` at daemon:104; `_budget.charge(2)` at daemon:119; `except BudgetExhausted` at daemon:131 |

---

### Requirements Coverage

| Requirement | Source Plan | Description                                                                                                   | Status    | Evidence                                                                                              |
|-------------|-------------|---------------------------------------------------------------------------------------------------------------|-----------|-------------------------------------------------------------------------------------------------------|
| NEWS-04     | 32-01       | System automatically runs news checks every 15 min during 08:00–22:00 local time via APScheduler daemon       | SATISFIED | `BlockingScheduler` + `add_job(..., "interval", minutes=15)`; `_is_trading_hours()` guard; `TRADING_HOUR_START=8`, `TRADING_HOUR_END=22` |
| NEWS-05     | 32-02       | System enforces an hourly API cost budget cap — skips remaining markets and logs a cutoff message when cap hit | SATISFIED | `HourlyCostBudget(cap=20)`; `BudgetExhausted` caught in per-trade loop; `logger.warning("COST CAP: ...")` with skipped count |
| NEWS-06     | 32-01       | User receives Telegram alert when material news event detected (question, summary, direction, magnitude)       | SATISFIED | `notifier.send_news_action_alert(reeval_result)` called per material trade at daemon:129; `send_news_action_alert` implemented in `scout/notifications/telegram.py:274` |

All three requirement IDs claimed across both plans are present in REQUIREMENTS.md and marked Complete for Phase 32. No orphaned requirements detected.

---

### Anti-Patterns Found

No anti-patterns found in `scout/news_daemon.py` or `tests/test_news_daemon.py`:

- No TODO/FIXME/PLACEHOLDER/XXX comments
- No stub returns (`return null`, `return {}`, `return []`)
- No console.log-only implementations
- No empty handlers

---

### Human Verification Required

#### 1. Trading-hours boundary enforcement at runtime

**Test:** Start `scout news-daemon` at 07:59 local time and observe the console.
**Expected:** "Outside trading hours (07:xx) — skipping cycle" is logged; no API calls fire. At 08:00 the next tick fires the full pipeline.
**Why human:** `_is_trading_hours()` uses `datetime.now().hour` (correct by inspection), but the boundary crossing can only be confirmed by live observation.

#### 2. Clean exit on Ctrl-C

**Test:** Start `scout news-daemon` inside trading hours, wait for one cycle to begin, then press Ctrl-C.
**Expected:** "News daemon stopped cleanly." log line appears; process exits with code 0; no hanging threads.
**Why human:** The `KeyboardInterrupt` catch and `scheduler.shutdown(wait=False)` are present in the code, but confirming no thread hang requires a live process test.

#### 3. No partial Telegram alert on budget cap

**Test:** Configure a tiny `HOURLY_SONNET_CAP` (e.g., 1) and run with 2+ open trades inside trading hours.
**Expected:** The first trade fires its check call, triggers `BudgetExhausted`, "COST CAP: ..." is logged, the second trade is skipped, and no Telegram alert fires for the second trade.
**Why human:** The code path (`charge(1)` before `check_news_for_trade`, breaking before `send_news_action_alert`) is correct by inspection, but confirming no alert fires requires an integration test with actual Telegram.

---

### Gaps Summary

None. All success criteria are satisfied.

---

## Verification Notes

**Architecture note on `check_all_open_trades` vs. per-trade iteration:** Plan 32-01 spec showed `check_all_open_trades` (batch), but Plan 32-02 correctly replaced this with per-trade iteration via `check_news_for_trade`. The final implementation matches Plan 32-02 intent — per-trade loop with budget charge before each call, enabling mid-cycle abort. This is the correct behavior for NEWS-05.

**`_budget` placement:** The budget singleton is module-level (not per-cycle), meaning it correctly accumulates charges across multiple 15-min APScheduler ticks within the same hour. The auto-reset via `_reset_if_new_hour()` on each `charge()` call is sound.

**Cap boundary:** `HourlyCostBudget.charge()` raises when `_count > _cap` (strictly greater), meaning at exactly `cap` calls, no exception is raised. At `cap + 1` calls total, the exception fires. This matches Test 2 in the test suite and the documented behavior.

---

_Verified: 2026-04-08T17:00:00Z_
_Verifier: Claude (gsd-verifier)_
