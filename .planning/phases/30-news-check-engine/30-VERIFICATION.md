---
phase: 30-news-check-engine
verified: 2026-04-08T17:00:00Z
status: passed
score: 4/4 must-haves verified
re_verification: false
---

# Phase 30: News Check Engine Verification Report

**Phase Goal:** User can run `scout news-check` and see materiality assessments for all open paper trades
**Verified:** 2026-04-08T17:00:00Z
**Status:** passed
**Re-verification:** No — initial verification

## Goal Achievement

### Observable Truths

| #   | Truth                                                                                                                    | Status     | Evidence                                                                                                             |
| --- | ------------------------------------------------------------------------------------------------------------------------ | ---------- | -------------------------------------------------------------------------------------------------------------------- |
| 1   | User can run `scout news-check` and see one row per open trade with question, materiality verdict, direction, est. shift | VERIFIED | `news_check` command in bridge.py (line 1421), Rich table rendered in `_news_check_async` with all required columns  |
| 2   | Claude Sonnet performs a live web search per trade via CLI subprocess and returns structured JSON                         | VERIFIED | `check_news_for_trade()` calls `subprocess.Popen(['claude', '-p', '--model', 'sonnet', ...])`; `_parse_response` handles JSON |
| 3   | News events shifting probability >5pp are flagged material; others produce 'not material' verdict                        | VERIFIED | `is_material = clamped_shift > _MATERIALITY_THRESHOLD_PP` (strict `>5.0`); all 12 threshold tests pass             |
| 4   | Running `scout news-check` with zero open trades exits cleanly with 'no open trades' message                             | VERIFIED | bridge.py line 1437-1439: `if not open_trades: console.print("[yellow]No open trades — nothing to check.[/yellow]"); return` |

**Score:** 4/4 truths verified

---

### Required Artifacts

| Artifact                       | Provides                                                                  | Status   | Details                                                                                         |
| ------------------------------ | ------------------------------------------------------------------------- | -------- | ----------------------------------------------------------------------------------------------- |
| `scout/news_checker.py`        | NewsCheckResult dataclass + check_news_for_trade() + check_all_open_trades() | VERIFIED | All three exports present, substantive (364 lines), importable — `all exports OK` confirmed    |
| `tests/test_news_checker.py`   | Unit tests: parse, threshold, empty-portfolio guard                       | VERIFIED | 12 tests, all PASS — covers material/not-material, exactly-5pp, LLM override, clamping, errors |

**Note:** `scout/cli/bridge.py` is modified (not created) — `news-check` command and `_news_check_async` at lines 1421-1466.

---

### Key Link Verification

| From                                     | To                                       | Via                                             | Status   | Details                                                                             |
| ---------------------------------------- | ---------------------------------------- | ----------------------------------------------- | -------- | ----------------------------------------------------------------------------------- |
| `bridge.py` news_check command           | `scout/news_checker.check_all_open_trades()` | `asyncio.run(_news_check_async())`              | WIRED    | Lines 1421-1424 (sync Click handler), 1427-1466 (async function calling check_all) |
| `check_news_for_trade()`                 | Claude CLI subprocess                    | `subprocess.Popen(['claude', '-p', '--model', 'sonnet', ...])` | WIRED    | Lines 271-309 in news_checker.py; exact pattern from context_engine.py              |
| `check_all_open_trades()`                | `scout.paper_trader.get_pending_trades()` | SQLAlchemy session — trades where actual_outcome IS NULL | WIRED    | Lines 331-335 in news_checker.py: `from scout.paper_trader import get_pending_trades; trades = get_pending_trades(session)` |

---

### Requirements Coverage

| Requirement | Description                                                                                                 | Status    | Evidence                                                                                       |
| ----------- | ----------------------------------------------------------------------------------------------------------- | --------- | ---------------------------------------------------------------------------------------------- |
| NEWS-01     | User can run `scout news-check` to trigger a news check for all open paper trades and see materiality assessments | SATISFIED | `@cli.command("news-check")` registered in bridge.py; Rich table renders per-trade materiality output |
| NEWS-02     | System searches the web for recent news using Claude Sonnet with web search tool                            | SATISFIED | `check_news_for_trade()` calls Claude CLI subprocess with `--model sonnet`; user_prompt instructs "Search the web for news in the last 7 days" |
| NEWS-03     | System flags news material when Sonnet estimates >5pp probability shift; skips non-material alerts          | SATISFIED | `_MATERIALITY_THRESHOLD_PP = 5.0`; `is_material = clamped_shift > _MATERIALITY_THRESHOLD_PP`; LLM's own `is_material` overridden by this threshold for consistency |

All three requirement IDs declared in PLAN frontmatter are satisfied. No orphaned requirements — REQUIREMENTS.md confirms NEWS-01, NEWS-02, NEWS-03 belong to Phase 30.

---

### Anti-Patterns Found

None. No TODO/FIXME/PLACEHOLDER comments, no empty implementations. The `return []` at `check_all_open_trades` line 335 is an intentional early-exit guard for the empty-portfolio case (required by Truth 4).

---

### Human Verification Required

#### 1. Live `scout news-check` with open trades

**Test:** Add one or more paper trades to the DB, then run `scout news-check` from the terminal.
**Expected:** One row per trade appears in a Rich table showing: truncated market question, YES/NO side, MATERIAL or not material verdict, direction (UP/DOWN/—), estimated shift in pp, and a news summary. Material trades show red "MATERIAL" text.
**Why human:** Requires live Claude CLI with web search capability and a populated paper trade portfolio; cannot stub subprocess in automated verification.

#### 2. Materiality rendering for a material trade

**Test:** If any trade is assessed material (>5pp shift), verify the row shows: bold red "MATERIAL" verdict, a direction (UP or DOWN), a non-zero "X.Xpp" shift value, and that the footer message reads "N material event(s) detected."
**Expected:** All material fields populated; non-material rows show "not material" in green, "—" for direction and shift.
**Why human:** Requires live web search result returning material news.

---

### Gaps Summary

No gaps. All four observable truths are verified, all artifacts exist and are substantive, all key links are wired, all three requirement IDs are satisfied, and no anti-patterns were found.

The `_parse_response` correctness is confirmed by 12 passing unit tests covering every edge case specified in the plan (material/not-material threshold, exactly-5pp boundary, LLM override, clamping to [0,100], missing fields, invalid JSON, empty articles, `checked_at` population).

The only items deferred to human verification are live-execution behaviors that require the Claude CLI binary and a populated paper trade portfolio.

---

_Verified: 2026-04-08T17:00:00Z_
_Verifier: Claude (gsd-verifier)_
