---
phase: 35-migrate-news-subsystem-to-gemini-flash-lite
verified: 2026-04-10T00:00:00Z
status: gaps_found
score: 10/11 must-haves verified
re_verification: false
gaps:
  - truth: "news_daemon startup log shows active provider"
    status: partial
    reason: "Startup log exists and fires correctly, but execute_reeval_action is called with reversed positional arguments in news_daemon.py — (session, reeval_result) instead of (result, session). The daemon would silently misfire on ADD/EXIT actions at runtime. This is a pre-existing bug surfaced by phase 35's modification of news_daemon.py."
    artifacts:
      - path: "scout/news_daemon.py"
        issue: "Line 151: execute_reeval_action(session, reeval_result) — arguments reversed vs. signature (result: ReEvalResult, session: Session)"
    missing:
      - "Fix argument order: await execute_reeval_action(reeval_result, session)"
human_verification:
  - test: "Run with SCOUT_NEWS_LLM=gemini-flash-lite and valid GEMINI_API_KEY — check llm_provider in results"
    expected: "llm_provider='gemini-flash-lite' on successful runs; 'gemini-flash-lite->claude-fallback' on Gemini API failure"
    why_human: "Live Gemini API call required; automated environment may not reflect production behavior"
  - test: "Run scout scan --top-n 3 and verify no Gemini calls in logs"
    expected: "Only Claude CLI subprocess calls in critical path; no google.genai imports triggered"
    why_human: "Requires live scan execution to inspect actual log output"
---

# Phase 35: Migrate News Subsystem to Gemini Flash-Lite — Verification Report

**Phase Goal:** Migrate the news subsystem (news_checker, news_reeval, news_daemon) to use Gemini Flash-Lite as the primary LLM provider, with Claude CLI as fallback. Controlled via SCOUT_NEWS_LLM env var. Backward compatible — existing Claude behavior unchanged when SCOUT_NEWS_LLM is unset.

**Verified:** 2026-04-10
**Status:** GAPS_FOUND (1 blocker bug)
**Re-verification:** No — initial verification

---

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | `import google.genai` succeeds after dependency install | VERIFIED | `uv run python -c "import google.genai"` passes; pyproject.toml has `google-genai>=1.0` |
| 2 | Settings() loads with gemini_api_key and scout_news_llm='claude' defaults | VERIFIED | `get_settings().scout_news_llm == 'claude'`; GEMINI_API_KEY env read correctly |
| 3 | call_gemini_json returns GeminiResult with parsed_json for valid prompt | VERIFIED | Live call returns `success=True, error=None`; GEMINI_API_KEY present in .env |
| 4 | call_gemini_json returns GeminiResult(success=False) on missing API key — does NOT raise | VERIFIED | No-key path returns `GeminiResult(success=False, error="GEMINI_API_KEY not set")` |
| 5 | With SCOUT_NEWS_LLM=claude (default): news_checker and news_reeval behave exactly as before | VERIFIED | 21 tests pass (`uv run python -m pytest tests/test_news_checker.py tests/test_news_reeval.py -x -q`) |
| 6 | With SCOUT_NEWS_LLM=gemini-flash-lite: check_news_for_trade() dispatches to Gemini; llm_provider set correctly | VERIFIED | `_dispatch()` in news_checker.py branches on `settings.scout_news_llm == "gemini-flash-lite"`; llm_provider_tag propagated to result |
| 7 | With Gemini failure: fallback to Claude CLI fires; llm_provider='gemini-flash-lite->claude-fallback' | VERIFIED | `_dispatch()` falls back to `_call_claude_cli()` when `result_text is None`; provider tag set correctly |
| 8 | ReEvalResult has llm_provider field; reeval_on_news() dispatches Bear+Bull via Gemini when configured | VERIFIED | `llm_provider: str = "claude"` on ReEvalResult; `_call_agent_dispatch()` used in asyncio.gather() |
| 9 | news_daemon startup log shows active provider | PARTIAL — pre-existing bug adjacent | Log line exists at line 204 (`logger.info("news-daemon starting with llm_provider=%s", _s.scout_news_llm)`), but `execute_reeval_action(session, reeval_result)` at line 151 has reversed arguments — ADD/EXIT actions would fail at runtime |
| 10 | scout scan --top-n 3 is unchanged: entirely on Claude CLI subprocess | VERIFIED | Gemini imports are lazy (inside `_call_gemini()`); scan path uses context_engine/debate which have no Gemini code |
| 11 | All test suites pass with SCOUT_NEWS_LLM=claude | VERIFIED | 21 tests pass in 0.29s |

**Score:** 10/11 truths verified (1 partial due to adjacent bug)

---

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `pyproject.toml` | google-genai>=1.0 dependency | VERIFIED | Line 20: `"google-genai>=1.0"` |
| `scout/config.py` | gemini_api_key and scout_news_llm Settings fields | VERIFIED | Lines 72-77; correct env var names and defaults |
| `scout/llm/__init__.py` | Package marker | VERIFIED | File exists (1 line, empty package marker) |
| `scout/llm/gemini_client.py` | call_gemini_json + GeminiResult dataclass | VERIFIED | Both exported; never-raise contract; retry logic; structured logging |
| `scout/news_checker.py` | Provider dispatch + llm_provider on NewsCheckResult | VERIFIED | `_call_claude_cli`, `_call_gemini`, `_dispatch()` present; `llm_provider` field on dataclass |
| `scout/news_reeval.py` | Provider dispatch + llm_provider on ReEvalResult | VERIFIED | `_call_agent_claude_cli`, `_call_agent_gemini`, `_call_agent_dispatch` present; `llm_provider` on ReEvalResult |
| `scout/news_daemon.py` | Startup log with active provider | VERIFIED (with caveat) | Log at line 204 confirmed; see bug note below |
| `ARCHITECTURE.md` | Multi-provider LLM constraint documentation | VERIFIED | "Multi-provider LLM on non-critical paths" section present at line 14 |

---

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `scout/llm/gemini_client.py` | `google.genai` | `genai.Client(api_key=...).models.generate_content()` | VERIFIED (deviation) | Plan specified `google.generativeai` pattern; executor used `google.genai` (new unified SDK) — correct fix, documented in SUMMARY as auto-fixed deviation |
| `scout/config.py` | `GEMINI_API_KEY` env var | `os.environ.get("GEMINI_API_KEY", None)` | VERIFIED | Line 73 confirmed |
| `scout/news_checker.py check_news_for_trade()` | `settings.scout_news_llm` | `from scout.config import get_settings; settings = get_settings()` | VERIFIED | Lines 369-371 |
| `scout/news_checker.py _call_gemini()` | `scout/llm/gemini_client.call_gemini_json()` | direct import | VERIFIED | Lines 321-322 |
| `scout/news_reeval.py reeval_on_news()` | `_call_agent_dispatch()` | dispatch on `settings.scout_news_llm` | VERIFIED | Lines 393-394, 420-423 |

---

### Requirements Coverage

Phase 35 plans use descriptive requirement strings (not IDs from REQUIREMENTS.md), because this is an infrastructure migration phase. REQUIREMENTS.md has no Phase 35 entries — no existing requirements were reassigned to this phase.

Plan 01 declared requirements:
- `gemini_client module` — SATISFIED (scout/llm/gemini_client.py created and functional)
- `config flags` — SATISFIED (gemini_api_key and scout_news_llm added to Settings)

Plan 02 declared requirements:
- `LLM provider dispatch in news_checker/news_reeval` — SATISFIED (dispatch logic verified in both files)
- `backward compatibility with SCOUT_NEWS_LLM=claude default` — SATISFIED (21 tests pass, default is "claude")

No orphaned REQUIREMENTS.md IDs found for Phase 35.

---

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| `scout/news_daemon.py` | 151 | `execute_reeval_action(session, reeval_result)` — args reversed vs. signature `(result, session)` | BLOCKER | ADD and EXIT actions would pass a `Session` as `result` and a `ReEvalResult` as `session` — runtime TypeError or silent failure in the real daemon cycle. The startup log itself works, but the action execution path is broken. This bug pre-dates phase 35 but was not caught during phase 35 modification of news_daemon.py. |

No TODO/FIXME/PLACEHOLDER patterns found in phase 35 files.
No stub implementations found.
No empty handlers found.

---

### SDK Deviation Note

Plan 01 specified `google-generativeai>=0.8.0` (deprecated SDK, module `google.generativeai`). The executor correctly installed `google-genai>=1.0` (new unified SDK, module `google.genai`) instead. The new SDK uses `genai.Client(api_key=...).models.generate_content()` instead of `genai.GenerativeModel(...).generate_content()`. This is a correct auto-fix — the deprecated SDK emits FutureWarning and is no longer maintained. The plan's key_link pattern `"google\\.generativeai"` no longer matches, but this is expected and correct.

---

### Human Verification Required

**1. Gemini Provider Path (Live Test)**

Test: Set `SCOUT_NEWS_LLM=gemini-flash-lite` with valid `GEMINI_API_KEY`, run `scout news-daemon` and observe first cycle.
Expected: Startup log shows `news-daemon starting with llm_provider=gemini-flash-lite`; news check results have `llm_provider='gemini-flash-lite'`.
Why human: Live API call and daemon execution required; automated environment can't confirm end-to-end daemon cycle.

**2. Claude Fallback Path (Live Test)**

Test: Set `GEMINI_API_KEY=invalid_key` and `SCOUT_NEWS_LLM=gemini-flash-lite`, run manual news check.
Expected: `llm_provider='gemini-flash-lite->claude-fallback'` on all results; valid analysis produced via Claude CLI.
Why human: Requires intentionally broken API key and live subprocess execution.

**3. Critical Path Isolation (Live Test)**

Test: Run `scout scan --top-n 3` with default settings.
Expected: No Gemini calls appear in logs; context_engine and debate use only Claude CLI subprocess.
Why human: Requires live scan execution to inspect actual log output; lazy import of Gemini makes static analysis insufficient.

---

### Gaps Summary

One gap was found:

**Bug: execute_reeval_action argument order reversed in news_daemon.py**

`scout/news_daemon.py` line 151 calls `execute_reeval_action(session, reeval_result)`, but the function signature is `execute_reeval_action(result: ReEvalResult, session: Session)`. The arguments are positionally reversed.

This is a pre-existing bug (present since Phase 32) that phase 35 did not introduce and did not fix. However, phase 35 modified `news_daemon.py` (adding the startup log) and the SUMMARY claims `news_daemon.py` as a key file with a "pass" self-check. The bug means that when a material event triggers ADD or EXIT in the live daemon cycle, the runtime would receive a Session object where ReEvalResult is expected — producing either a TypeError or silently wrong behavior.

The startup log truth itself is VERIFIED (line 204 fires correctly). The gap is that `news_daemon.py` cannot correctly execute ADD/EXIT actions, which is a core part of the news daemon's job.

**Fix required:** Change line 151 from `await execute_reeval_action(session, reeval_result)` to `await execute_reeval_action(reeval_result, session)`.

---

_Verified: 2026-04-10_
_Verifier: Claude (gsd-verifier)_

---

## Hotfix Note

The blocker surfaced during phase 35 verification (`execute_reeval_action` argument order reversed in `news_daemon.py:151`) was a Phase 32 regression unrelated to phase 35 deliverables. It was resolved as an out-of-scope hotfix in commit `1a76e32` without reopening the phase. All 26 tests pass post-fix (21 news_checker/reeval + 5 news_daemon).
