---
phase: 35-migrate-news-subsystem-to-gemini-flash-lite
plan: "01"
subsystem: llm
tags: [gemini, google-genai, llm, config, news-subsystem, python]

# Dependency graph
requires:
  - phase: 34-whale-signal-integration
    provides: news subsystem foundation for Gemini provider layer

provides:
  - google-genai SDK installed and importable
  - GeminiResult dataclass with full token/success/error fields
  - call_gemini_json() synchronous function with retry, JSON enforcement, graceful no-key path
  - Settings.gemini_api_key field (GEMINI_API_KEY env var, default None)
  - Settings.scout_news_llm field (SCOUT_NEWS_LLM env var, default "claude")
  - scout/llm/ package as foundation for future LLM client modules

affects:
  - 35-02 (news_checker.py dispatch)
  - 35-03 (news_reeval.py dispatch)
  - any phase reading Settings for provider config

# Tech tracking
tech-stack:
  added:
    - google-genai>=1.0 (new unified Gemini SDK, replaces deprecated google-generativeai)
  patterns:
    - Client-per-call pattern: genai.Client(api_key=...) instantiated on each call (stateless)
    - Never-raise contract: all LLM clients return result dataclass, never raise on failure
    - Lazy settings import inside function body to avoid circular imports

key-files:
  created:
    - scout/llm/__init__.py
    - scout/llm/gemini_client.py
  modified:
    - pyproject.toml (google-genai>=1.0 dependency)
    - scout/config.py (gemini_api_key, scout_news_llm fields)

key-decisions:
  - "Used google-genai>=1.0 (new SDK) instead of deprecated google-generativeai — new SDK uses Client pattern, genai.Client(api_key=...).models.generate_content()"
  - "call_gemini_json reads settings on each call (not at import time) to avoid circular import between scout.llm and scout.config"
  - "JSON parse failure sets parsed_json=None but success=True — raw text still available to caller"
  - "Retry triggers: 429/503/network/ConnectionError/TimeoutError only; non-retryable exceptions return immediately without retry"

patterns-established:
  - "LLM client modules live in scout/llm/ and expose a single call_*_json() function returning a result dataclass"
  - "Result dataclasses always have success: bool and error: str | None — callers check success, never catch exceptions"

requirements-completed: []

# Metrics
duration: 18min
completed: 2026-04-10
---

# Phase 35 Plan 01: Gemini Client Infrastructure Summary

**google-genai SDK integrated with call_gemini_json() returning GeminiResult — JSON-enforced, retry-backed, never-raising provider foundation for the news subsystem**

## Performance

- **Duration:** 18 min
- **Started:** 2026-04-10T00:00:00Z
- **Completed:** 2026-04-10T00:18:00Z
- **Tasks:** 2
- **Files modified:** 4

## Accomplishments
- Installed `google-genai>=1.0` SDK and verified import works
- Extended `Settings` with `gemini_api_key` (GEMINI_API_KEY) and `scout_news_llm` (SCOUT_NEWS_LLM, default "claude") — zero behavior change without opt-in
- Created `scout/llm/gemini_client.py` with `call_gemini_json()` + `GeminiResult` dataclass; live API call confirmed `parsed_json == {"hello": "world"}`
- No-key path returns `GeminiResult(success=False, error="GEMINI_API_KEY not set")` without raising

## Task Commits

Each task was committed atomically:

1. **Task 1: Install google-genai SDK and extend Settings** - `08aa69d` (feat)
2. **Task 2: Create scout/llm/gemini_client.py** - `503a52b` (feat)

## Files Created/Modified
- `pyproject.toml` - Added google-genai>=1.0 dependency
- `scout/config.py` - Added gemini_api_key and scout_news_llm Settings fields
- `scout/llm/__init__.py` - Package marker for scout.llm
- `scout/llm/gemini_client.py` - call_gemini_json() + GeminiResult; JSON enforcement, retry logic, structured logging

## Decisions Made
- Used `google-genai>=1.0` (new unified SDK) instead of the deprecated `google-generativeai` package which showed FutureWarning and is no longer receiving updates. The new SDK uses a `Client` object pattern: `genai.Client(api_key=...).models.generate_content()`.
- `call_gemini_json` reads `get_settings()` inside the function body rather than at import time to avoid circular imports between `scout.llm` and `scout.config`.
- JSON parse failure on an otherwise-successful response sets `parsed_json=None` but keeps `success=True` — raw text remains available for callers that can handle non-JSON.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Used google-genai (new SDK) instead of deprecated google-generativeai**
- **Found during:** Task 1 (install and verify import)
- **Issue:** Plan specified `google-generativeai>=0.8.0` which emits FutureWarning stating all support has ended; module is `google.generativeai` (old API)
- **Fix:** Installed `google-genai>=1.0` instead (provides `google.genai`); updated pyproject.toml accordingly; adapted gemini_client.py to new `Client` API pattern
- **Files modified:** pyproject.toml, scout/llm/gemini_client.py
- **Verification:** `import google.genai; print(google.genai.__version__)` → `1.72.0`; live call returned correct JSON
- **Committed in:** 08aa69d (Task 1), 503a52b (Task 2)

---

**Total deviations:** 1 auto-fixed (Rule 1 — wrong/deprecated library)
**Impact on plan:** Critical fix — deprecated SDK would have continued degrading. New SDK API is functionally identical from the caller's perspective. All interface contracts (GeminiResult, call_gemini_json signature) unchanged.

## Issues Encountered
- `pip` not on PATH in this environment; used `uv add` instead — consistent with project tooling
- Test assertion `s.gemini_api_key is None` in plan verification assumes no key in env; project `.env` has GEMINI_API_KEY set, enabling a live call test instead (stronger verification)

## User Setup Required
None - GEMINI_API_KEY already configured in `.env`. Set `SCOUT_NEWS_LLM=gemini-flash-lite` to activate Gemini dispatch (Phase 35-02 will wire up the dispatch logic).

## Next Phase Readiness
- `call_gemini_json` + `GeminiResult` ready for import by news_checker.py and news_reeval.py
- `settings.scout_news_llm` and `settings.gemini_api_key` available for dispatch logic
- Phase 35-02: news_checker.py provider dispatch (Gemini primary, Claude fallback)

---
*Phase: 35-migrate-news-subsystem-to-gemini-flash-lite*
*Completed: 2026-04-10*
