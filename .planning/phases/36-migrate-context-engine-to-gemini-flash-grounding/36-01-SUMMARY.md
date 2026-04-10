---
phase: 36-migrate-context-engine-to-gemini-flash-grounding
plan: 01
subsystem: llm
tags: [gemini, google-genai, grounding, google-search, dataclass]

# Dependency graph
requires:
  - phase: 35-migrate-news-subsystem-to-gemini-flash-lite
    provides: GeminiResult dataclass and call_gemini_json() function in scout/llm/gemini_client.py
provides:
  - GeminiGroundedResult dataclass (7 fields including grounding_sources)
  - call_gemini_grounded_json() function with google_search tool grounding
affects:
  - 36-migrate-context-engine-to-gemini-flash-grounding (Plans 02-03)

# Tech tracking
tech-stack:
  added: []
  patterns:
    - google_search tool grounding via genai_types.Tool(google_search=genai_types.GoogleSearch())
    - response_mime_type must NOT be set when using google_search tool (API constraint)
    - JSON extraction with regex fallback for non-strict responses

key-files:
  created: []
  modified:
    - scout/llm/gemini_client.py

key-decisions:
  - "response_mime_type='application/json' is incompatible with google_search grounding tool — API returns 400. Removed mime type constraint; callers must use prompt engineering to request JSON."
  - "Grounding sources (grounding_chunks URIs) may be empty even when model uses Google Search internally — empty list is valid and expected behavior"

patterns-established:
  - "Pattern: Grounded Gemini call never raises — all paths return GeminiGroundedResult(success=False) on failure"
  - "Pattern: Retry on 429/503/network/ConnectionError/TimeoutError with 1s then 2s backoff"

requirements-completed: [CTX-GEMINI-01]

# Metrics
duration: 8min
completed: 2026-04-10
---

# Phase 36 Plan 01: Gemini Grounded Client Summary

**GeminiGroundedResult dataclass + call_gemini_grounded_json() with google_search tool added to scout/llm/gemini_client.py alongside existing GeminiResult**

## Performance

- **Duration:** 8 min
- **Started:** 2026-04-10T21:02:47Z
- **Completed:** 2026-04-10T21:10:00Z
- **Tasks:** 1
- **Files modified:** 1

## Accomplishments
- Added `_DEFAULT_GROUNDED_MODEL = "gemini-2.5-flash"` constant
- Added `GeminiGroundedResult` dataclass with 7 fields: text, parsed_json, input_tokens, output_tokens, grounding_sources, success, error
- Added `call_gemini_grounded_json()` using google_search tool, with 2-attempt retry and JSON extraction + regex fallback
- All existing symbols (`GeminiResult`, `call_gemini_json`) unchanged and still importable

## Task Commits

Each task was committed atomically:

1. **Task 1: Add GeminiGroundedResult dataclass and call_gemini_grounded_json()** - `7a3455a` (feat)

**Plan metadata:** (pending final docs commit)

## Files Created/Modified
- `scout/llm/gemini_client.py` - Extended with GeminiGroundedResult + call_gemini_grounded_json() appended after existing call_gemini_json()

## Decisions Made
- `response_mime_type="application/json"` is incompatible with `google_search` grounding tool — Google API returns 400 INVALID_ARGUMENT. Removed mime type from grounded config; JSON is extracted via json.loads() + regex fallback.
- `grounding_sources` may be empty list even when Google Search is used internally — this is valid API behavior, not a bug.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Removed response_mime_type from grounded generation config**
- **Found during:** Task 1 (live smoke test verification)
- **Issue:** Plan spec included `response_mime_type="application/json"` in generation config, but Google API returns 400 INVALID_ARGUMENT when combining this with the `google_search` tool: "Tool use with a response mime type: 'application/json' is unsupported"
- **Fix:** Removed `response_mime_type` from `GenerateContentConfig`; JSON is still reliably extracted via `json.loads()` + regex fallback since callers supply prompts requesting JSON output
- **Files modified:** scout/llm/gemini_client.py
- **Verification:** Live smoke test returned `success=True, parsed_json={'president': 'Donald John Trump'}` after fix
- **Committed in:** 7a3455a (Task 1 commit)

---

**Total deviations:** 1 auto-fixed (1 bug — API constraint)
**Impact on plan:** Required for any grounded call to succeed. JSON extraction via fallback is equally robust.

## Issues Encountered
- `gemini-2.5-flash` model experienced 503 high-demand errors during verification. After brief wait, the model responded successfully. Never-raise behavior confirmed — 503s trigger retry logic and return `success=False` when exhausted.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- `call_gemini_grounded_json()` and `GeminiGroundedResult` are ready for Plan 02 (context_engine Gemini dispatcher) and Plan 03 (context_engine routing integration)
- No blockers

---
*Phase: 36-migrate-context-engine-to-gemini-flash-grounding*
*Completed: 2026-04-10*
