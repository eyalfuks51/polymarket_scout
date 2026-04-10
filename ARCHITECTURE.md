# Polymarket Scout — Architecture Reference

## Architectural Constraints

**Claude** runs exclusively via CLI subprocess (`subprocess.Popen(["claude", ...])`) due to Max plan
constraints — no Anthropic SDK, no Anthropic API keys.

**Non-Claude LLM providers** (Gemini, etc.) MAY use API keys via env vars for cost optimization
on non-critical paths (news monitoring, classification). Critical paths (v2.0 context_engine,
debate Bear/Bull/Calibrator) remain on Claude CLI subprocess.

## Key Design Decisions

### Multi-Provider LLM Architecture

The system uses multiple LLM providers for cost optimization on non-critical-or-research paths,
with Claude CLI as fallback and for the adversarial debate (which remains Claude-only permanently).

| Path | Module | Provider | Control Env Var | Model |
|------|--------|----------|-----------------|-------|
| News monitoring | scout/news_checker.py | Gemini Flash-Lite (default) / Claude fallback | SCOUT_NEWS_LLM | gemini-2.5-flash-lite |
| News re-evaluation | scout/news_reeval.py | Gemini Flash-Lite (default) / Claude fallback | SCOUT_NEWS_LLM | gemini-2.5-flash-lite |
| Context aggregation | scout/context_engine.py | Gemini 2.5 Flash (default gemini-flash) / Claude fallback | SCOUT_CONTEXT_LLM | gemini-2.5-flash |
| Adversarial debate | scout/debate.py | Claude CLI only (permanent) | N/A | claude-opus-4 |

**Rollback:** Set `SCOUT_CONTEXT_LLM=claude` (or unset) to revert context to Claude CLI. Set
`SCOUT_NEWS_LLM=claude` (or unset) to revert news to Claude CLI. No code deploy required for either.

**Grounding:** `context_engine` uses `google_search` grounding via Gemini 2.5 Flash, providing
real-time web search equivalent to Claude's web search tool.

**Provider tracking:** `paper_trade_logs.context_llm_provider` records which provider generated
context for each paper trade signal. Values: `"claude"`, `"gemini-flash"`,
`"gemini-flash->claude-fallback"`.

Configure via environment variables:
- `SCOUT_NEWS_LLM=gemini-flash-lite` — use Gemini Flash-Lite for news monitoring/reeval (Claude fallback)
- `SCOUT_NEWS_LLM=claude` (default) — Claude CLI for news, no Gemini calls
- `SCOUT_CONTEXT_LLM=gemini-flash` — use Gemini 2.5 Flash with grounding for context (Claude fallback)
- `SCOUT_CONTEXT_LLM=claude` (default) — Claude CLI for context, no Gemini calls
- `GEMINI_API_KEY=<key>` — required when using any Gemini provider

### CLI Subprocess Pattern

All Claude calls use `subprocess.Popen(["claude", "-p", "--model", "sonnet", "--output-format", "json", "--dangerously-skip-permissions"])`.
Output is parsed from the JSON `result` field. Token counts extracted from `usage.input_tokens` / `usage.output_tokens`.

### v2.0 Pipeline (Context via Gemini or Claude, Debate Claude-only)

```
fetch_markets() → filter_markets() → context_engine() → fair_value() → debate() → paper_trade()
```

Context engine dispatches to Gemini or Claude based on `SCOUT_CONTEXT_LLM`. Fair value and debate
always use Claude CLI subprocess. Debate (Bear/Bull/Calibrator) is permanently Claude-only.

### News Subsystem Pipeline (Gemini-capable)

```
get_pending_trades() → check_news_for_trade() → [if material] reeval_on_news() → execute_reeval_action()
```

Provider dispatch is per-trade based on `SCOUT_NEWS_LLM` env var. Fallback chain:
`gemini-flash-lite → claude-cli` on Gemini API failure.
