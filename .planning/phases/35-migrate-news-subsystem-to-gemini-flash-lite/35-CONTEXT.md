# Phase 35: Migrate news subsystem to Gemini Flash-Lite - Context

**Gathered:** 2026-04-10
**Status:** Ready for planning
**Source:** PRD Express Path (gsd-news-daemon-gemini-migration.md)

<domain>
## Phase Boundary

This phase is a **backend LLM swap only** for the news monitoring subsystem. It delivers:
- `scout/llm/gemini_client.py` — new multi-provider client module
- `scout/news_checker.py` refactored with provider dispatch (Gemini primary, Claude fallback)
- `scout/news_reeval.py` refactored with identical provider dispatch pattern
- `scout/config.py` extended with `gemini_api_key` and `scout_news_llm` settings
- `requirements.txt` updated with `google-generativeai>=0.8.0`
- `ARCHITECTURE.md` updated with new constraint statement
- Startup log in `news_daemon.py` printing active provider

**NOT in scope:** context_engine, debate, pipeline, DB schema, prompt rewrites.

</domain>

<decisions>
## Implementation Decisions

### Architectural Constraint (locked)
- Claude runs exclusively via CLI subprocess (`subprocess.Popen(["claude", ...])`) for all critical paths
- Non-Claude LLM providers (Gemini) MAY use API keys via env vars for **non-critical paths only** (news monitoring, classification)
- Critical paths (context_engine, debate Bear/Bull/Calibrator) remain Claude CLI subprocess — untouched

### New Config Fields (locked)
- Add `gemini_api_key: str | None = None` to `Settings` (env: `GEMINI_API_KEY`)
- Add `scout_news_llm: str = "claude"` to `Settings` (env: `SCOUT_NEWS_LLM`; valid: `"claude"`, `"gemini-flash-lite"`)
- Default `"claude"` ensures zero behavior change without explicit opt-in

### gemini_client.py Interface (locked)
```python
def call_gemini_json(
    prompt: str,
    model: str = "gemini-2.5-flash-lite",
    timeout_s: int = 60,
    use_grounding: bool = False,
) -> GeminiResult
```
- `GeminiResult` dataclass: `text: str`, `parsed_json: dict | None`, `input_tokens: int`, `output_tokens: int`, `success: bool`, `error: str | None`
- Uses `google.generativeai` with `response_mime_type="application/json"` to enforce JSON output
- Internal retry: up to 2 attempts with exponential backoff (1s, 2s) on network errors / 429 / 5xx
- Logs every call to `"scout.llm.gemini"` logger with tokens and duration
- On final failure: returns `GeminiResult(success=False, error=...)` — does NOT raise exceptions

### news_checker.py Dispatch Pattern (locked)
- Extract current Claude call logic → private `_call_claude_cli(prompt: str) -> tuple[dict | None, int, int]`
- Add parallel `_call_gemini(prompt: str) -> tuple[dict | None, int, int]` using `call_gemini_json`
- Top of `check_news_for_trade()`: read `settings.scout_news_llm`
  - `"gemini-flash-lite"` → try `_call_gemini()` first; if `parsed_json is None`, fallback to `_call_claude_cli()` with warning log: `"Gemini failed, falling back to Claude CLI"`
  - `"claude"` (default) → current behavior, no change
- **Prompts stay COMPLETELY IDENTICAL** between providers — no rewriting
- Add `llm_provider: str` field to `NewsCheckResult` (values: `"claude"` / `"gemini-flash-lite"` / `"gemini-flash-lite→claude-fallback"`)
- `_parse_response()` unchanged — operates on dict, doesn't care about source

### news_reeval.py Dispatch Pattern (locked)
- Apply **exact same pattern** as news_checker.py
- `_call_claude_cli` / `_call_gemini` / dispatch / fallback / `llm_provider` field in result
- Read news_reeval.py first to understand current Claude call structure before wrapping

### news_daemon.py (locked, minimal change)
- No daemon logic changes
- Add startup log: `logger.info(f"news-daemon starting with llm_provider={settings.scout_news_llm}")`

### ARCHITECTURE.md Update (locked)
- Update line ~90: replace "quick-9" note with new constraint text
- Add to "Key Design Decisions": Multi-provider LLM section explaining news subsystem uses Gemini, Claude remains fallback and default, critical paths are Claude-only

### .env.example (locked, conditional)
- If file exists: add `GEMINI_API_KEY=` and `SCOUT_NEWS_LLM=claude`
- If file doesn't exist: skip

### What NOT to Touch (locked)
- `scout/context_engine.py` — untouched
- `scout/debate.py` — untouched
- `scout/pipeline.py` — untouched
- `scout/analysis/claude_runner.py` — untouched
- `NewsCheckResult` schema: only add `llm_provider` field, nothing else
- DB schema: no changes
- Prompts in news_checker/news_reeval: no rewrites

### Claude's Discretion
- Module organization within `scout/llm/` (file naming, `__init__.py` exports)
- Exact logging format (tokens, duration) in gemini_client
- How to handle `use_grounding=True` in the free tier (likely no-op or warning)
- Test file organization (unit vs integration, where to put smoke test)

</decisions>

<specifics>
## Specific Ideas

### Dependency
```
google-generativeai>=0.8.0
```
Verify install: `python -c "import google.generativeai; print('ok')"`

### Execute Order (verification gates)
1. `pip install google-generativeai` + update requirements.txt → verify import
2. Create `scout/llm/gemini_client.py` → smoke test with real API key: `call_gemini_json('Return JSON: {"hello": "world"}')` → `parsed_json == {"hello": "world"}`
3. Update `scout/config.py` → verify `Settings()` loads without error
4. Refactor `scout/news_checker.py` → run existing tests with `SCOUT_NEWS_LLM=claude`, verify nothing breaks
5. Manual test with `SCOUT_NEWS_LLM=gemini-flash-lite` → `llm_provider == "gemini-flash-lite"`
6. Fallback test: `GEMINI_API_KEY=invalid_key_test` + `SCOUT_NEWS_LLM=gemini-flash-lite` → warning log, `llm_provider == "gemini-flash-lite→claude-fallback"`, result still valid
7. Refactor `scout/news_reeval.py` same way → same three checks
8. Run `scout news-daemon` in debug mode → log shows `llm_provider=gemini-flash-lite` at startup
9. Update `ARCHITECTURE.md`

### Verification Checklist (UAT)
- `pip list | grep google-generativeai` shows package
- `scout news-daemon` with `SCOUT_NEWS_LLM=claude` (no API key): backward compatible, exactly as before
- `scout news-daemon` with `SCOUT_NEWS_LLM=gemini-flash-lite` + valid key: log shows provider, calls succeed, no claude CLI calls in news-checker logs
- Fallback: broken key → Claude CLI invoked, result valid
- `NewsCheckResult.llm_provider` appears in logs and every result
- `ARCHITECTURE.md` updated
- **Sanity run**: `scout scan --top-n 3` → scan unchanged, entirely on Claude (context_engine + debate) — critical regression check

</specifics>

<deferred>
## Deferred Ideas

- Context engine migration to Gemini (planned as next step after this stabilizes 24-48h)
- Google Search grounding in context_engine (more complex, requires separate phase)
- Task Scheduler env var update (`SCOUT_NEWS_LLM=gemini-flash-lite`, `GEMINI_API_KEY`) — post-execution manual step, not code

</deferred>

---

*Phase: 35-migrate-news-subsystem-to-gemini-flash-lite*
*Context gathered: 2026-04-10 via PRD Express Path (gsd-news-daemon-gemini-migration.md)*
