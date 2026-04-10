# Polymarket Scout — Architecture Reference

## Architectural Constraints

**Claude** runs exclusively via CLI subprocess (`subprocess.Popen(["claude", ...])`) due to Max plan
constraints — no Anthropic SDK, no Anthropic API keys.

**Non-Claude LLM providers** (Gemini, etc.) MAY use API keys via env vars for cost optimization
on non-critical paths (news monitoring, classification). Critical paths (v2.0 context_engine,
debate Bear/Bull/Calibrator) remain on Claude CLI subprocess.

## Key Design Decisions

### Multi-provider LLM on non-critical paths

The news subsystem (`news_checker`, `news_reeval`) supports Gemini Flash-Lite via API key for cost
optimization. Claude CLI remains the fallback and the default (`SCOUT_NEWS_LLM=claude`). Critical
paths (context_engine, debate) are Claude-only and will not be migrated without a dedicated phase.

Configure via environment variables:
- `SCOUT_NEWS_LLM=gemini-flash-lite` — use Gemini as primary (Claude as fallback)
- `SCOUT_NEWS_LLM=claude` (default) — current behavior, no Gemini calls
- `GEMINI_API_KEY=<key>` — required when using gemini-flash-lite

### CLI Subprocess Pattern

All Claude calls use `subprocess.Popen(["claude", "-p", "--model", "sonnet", "--output-format", "json", "--dangerously-skip-permissions"])`.
Output is parsed from the JSON `result` field. Token counts extracted from `usage.input_tokens` / `usage.output_tokens`.

### v2.0 Pipeline (Critical Path — Claude CLI only)

```
fetch_markets() → filter_markets() → context_engine() → fair_value() → debate() → paper_trade()
```

Each stage uses Claude CLI subprocess. No Gemini calls on this path.

### News Subsystem Pipeline (Gemini-capable)

```
get_pending_trades() → check_news_for_trade() → [if material] reeval_on_news() → execute_reeval_action()
```

Provider dispatch is per-trade based on `SCOUT_NEWS_LLM` env var. Fallback chain:
`gemini-flash-lite → claude-cli` on Gemini API failure.
