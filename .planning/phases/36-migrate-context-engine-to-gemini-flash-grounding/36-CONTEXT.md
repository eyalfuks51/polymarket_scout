# Phase 36: Migrate context_engine to Gemini 2.5 Flash with Grounding — Context

**Gathered:** 2026-04-10
**Status:** Ready for planning
**Source:** PRD Express Path (gsd-context-engine-gemini-migration.md)

<domain>
## Phase Boundary

Migrate `scout/context_engine.py` LLM backend from Claude CLI subprocess to **Gemini 2.5 Flash with `google_search` grounding**, while keeping Claude as automatic fallback and preserving the `ContextReport` contract bit-for-bit.

The context engine is the largest Claude token consumer in v2.0, running on every market that passes structural filters. Goal is cost/rate reduction via the Gemini free tier (500 RPD) without changing the intelligence contract downstream.

**In scope:**
- `scout/llm/gemini_client.py` — add `call_gemini_grounded_json()` with grounding support
- `scout/config.py` — add `scout_context_llm` setting
- `scout/context_engine.py` — add `llm_provider` field to `ContextReport`, refactor dispatch
- `scout/db/models.py` — add `context_llm_provider` nullable column to `PaperTradeLogRow`
- `scripts/migrate_add_context_llm_provider.py` — idempotent SQLite migration
- `scout/paper_trader.py` — populate `context_llm_provider` from `ContextReport.llm_provider`
- `ARCHITECTURE.md` — document multi-provider context engine

**Out of scope (hard boundaries):**
- `scout/debate.py` — stays 100% Claude CLI, do not touch
- `scout/fair_value.py` — deterministic, no change
- `scout/pipeline.py` — orchestrator logic, no change
- `scout/analysis/claude_runner.py` — no change
- `scout/news_*.py` — owned by Phase 35, no change

</domain>

<decisions>
## Implementation Decisions

### Stage 1 — Gemini Grounded Client
- Add `GeminiGroundedResult` dataclass with fields: `text`, `parsed_json`, `input_tokens`, `output_tokens`, `grounding_sources: list[str]`, `success`, `error`
- Add `call_gemini_grounded_json(prompt, model="gemini-2.5-flash", timeout_s=120) -> GeminiGroundedResult`
- Use `google.generativeai` with `tools=[{"google_search": {}}]` for grounding
- Use `response_mime_type="application/json"` for JSON enforcement
- JSON extraction fallback: if `json.loads(response.text)` fails, regex-extract first `{...}` block and retry
- Extract `grounding_sources` from `response.candidates[0].grounding_metadata.grounding_chunks` (empty list if missing)
- Internal retry: up to 2 attempts with exponential backoff (1s, 2s) on network errors / 429 / 5xx
- Log to `"scout.llm.gemini"` logger: `model`, `input_tokens`, `output_tokens`, `duration_ms`, `grounding_sources_count`, `success`
- Never raise — return `GeminiGroundedResult(success=False, error=...)` on final failure

### Stage 2 — Config and Schema
- `Settings.scout_context_llm: str = "claude"` — env var `SCOUT_CONTEXT_LLM`, valid values: `"claude"`, `"gemini-flash"`
- `ContextReport.llm_provider: str = "claude"` — new optional field with default, additive only
- `PaperTradeLogRow.context_llm_provider: Mapped[str | None]` — nullable column, default None
- Table name confirmed: `paper_trade_logs` (class `PaperTradeLogRow`)
- Migration script: `scripts/migrate_add_context_llm_provider.py` — idempotent (catch duplicate column error)

### Stage 3 — Dispatch Refactor
- Prompt construction is clean (simple f-string + 2 conditional domain_profile appends)
- Extract `_build_context_prompt(market, domain_profile=None) -> str` as shared helper
- Extract current Claude logic into `_generate_context_claude(market, domain_profile) -> ContextReport`
- Add `_generate_context_gemini(market, domain_profile) -> ContextReport | None` (returns None on any failure)
- Sanity checks in Gemini path: `llm_adj` missing/non-numeric/outside `[-0.15, +0.15]` → return None; `abs(llm_adj) >= 0.099` → WARNING but return; empty news or comparables → WARNING but return
- Set `report.llm_provider = "gemini-flash"` before returning from Gemini path
- Fallback: if Gemini returns None, call `_generate_context_claude()` and set `llm_provider = "gemini-flash→claude-fallback"`
- Default (claude): call `_generate_context_claude()` and set `llm_provider = "claude"`
- Note: `generate_context_report()` is currently `async` — preserve the async interface, Gemini call can be sync inside `asyncio.to_thread` like the existing Claude subprocess call
- Byte-identical prompt requirement: use exact same `_build_context_prompt()` for both paths, no Gemini-specific tuning

### Stage 4 — Integration + Docs
- Integration test: `scout scan --top-n 3` with `SCOUT_CONTEXT_LLM=gemini-flash`
- Verify debate stage still uses Claude CLI (grep logs for Bear/Bull/Calibrator)
- SQLite query: `SELECT context_llm_provider, COUNT(*) FROM paper_trade_logs GROUP BY context_llm_provider`
- ARCHITECTURE.md: extend "Multi-provider LLM" section with context engine entry
- Task Scheduler env update is a manual documented step, not code

### Rollback Contract
- `SCOUT_CONTEXT_LLM=claude` (or unset) reverts all behavior — must be preserved throughout refactor
- No code deploy needed to roll back — this invariant is load-bearing

### Claude's Discretion
- Plan breakdown into sub-plans (suggest 1 plan per stage = 4 plans, wave-based where possible)
- Async interface: `generate_context_report` is async — Gemini path should use `asyncio.to_thread` like Claude path
- How to thread `ContextReport` through `paper_trader.py` write site (read the file to find the write site)

</decisions>

<specifics>
## Specific Ideas

- `GeminiGroundedResult` dataclass to be added alongside existing `call_gemini_json()` in `scout/llm/gemini_client.py`
- Smoke test command: `uv run python -c "from scout.llm.gemini_client import call_gemini_grounded_json; r = call_gemini_grounded_json('Who is the current president of the United States? Return JSON with key president.'); print(r)"`
- Config verification: `uv run python -c "from scout.config import Settings; s = Settings(); print(s.scout_context_llm)"` → `claude`
- Fallback test: set `GEMINI_API_KEY=invalid_test_key` and verify fallback log + `llm_provider="gemini-flash→claude-fallback"`
- Grounding model: `"gemini-2.5-flash"` (not 2.0, not Flash-Lite — this is a different model than Phase 35)

</specifics>

<deferred>
## Deferred Ideas

- Prompt tuning for Gemini (explicitly forbidden — byte-identical prompt is a hard requirement)
- Gemini path in `debate.py` (explicitly out of scope — separate decision)
- Multiple Gemini API keys for rate limit splitting (monitoring plan item, not code)
- Pinning grounded results for determinism (non-determinism is acceptable and expected)

</deferred>

---

*Phase: 36-migrate-context-engine-to-gemini-flash-grounding*
*Context gathered: 2026-04-10 via PRD Express Path*
