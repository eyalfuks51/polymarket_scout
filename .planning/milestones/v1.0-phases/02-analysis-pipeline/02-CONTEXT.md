# Phase 2: Analysis Pipeline - Context

**Gathered:** 2026-03-29
**Status:** Ready for planning

<domain>
## Phase Boundary

Stateless analysis pipeline: market filtering, Claude AI probability estimation via Claude Code tasks (not API), whale tracking via CLOB API, composite signal scoring, and configurable rules engine. Paper trading execution is Phase 3.

</domain>

<decisions>
## Implementation Decisions

### Architecture Pivot: Claude Code as AI Brain
- **No Anthropic SDK / API key** — Claude Code IS the AI analysis layer
- Python handles data collection only (Gamma/CLOB APIs, store in DB)
- Claude Code tasks (`claude --task`) read market candidates, analyze them (probability estimation + web search for news), and write recommendations back
- News enrichment (AI-05) uses Claude's built-in web search during task execution — no separate search API needed
- Flow: Python cron collects data → Claude Code task analyzes → Python reads results and manages portfolio/notifications/dashboard

### Two-Tier Model System
- **Tier 1 (Sonnet):** Scans all candidate markets, estimates probabilities, identifies edge
- **Tier 2 (Opus):** Only markets where Tier 1 found edge > threshold AND confidence MEDIUM+ get re-analyzed
- Opus analyzes **independently** (price-blind again, no Sonnet reasoning) — convergence of two independent estimates is the signal
- Two separate `claude --task` invocations with explicit `--model` flags
- Python orchestrates: runs Sonnet task first, filters short list, runs Opus task on short list
- Both models configurable via env vars (SCOUT_TIER1_MODEL, SCOUT_TIER2_MODEL)

### Claude Prompt Design
- **Price-blind two-phase approach** per requirement AI-01
- Phase 1 (blind): Claude receives only question, description, and time to expiry — NO volume, liquidity, or market price to avoid anchoring
- Phase 2 (comparison): After Claude estimates probability, market price is revealed for edge calculation
- **Static prompt templates** versioned in `prompts/` directory (e.g., `prompts/tier1_scan.md`, `prompts/tier2_deep.md`)
- Claude Code task reads prompt, calls `scout export-candidates` for data via Bash tool

### Binary Markets Only
- Skip multi-outcome markets for v1
- Only analyze Yes/No binary markets where edge calculation is straightforward
- Multi-outcome support deferred to future iteration

### CLI Bridge Commands
- `scout export-candidates` — exports filtered market candidates to stdout/JSON for Claude Code task consumption
- `scout import-recommendations` — reads Claude's analysis results and writes to recommendations table in DB
- Clean separation: Python owns DB, Claude Code owns analysis
- Both commands testable independently

### Whale Tracking
- Track trades over $10K via CLOB API trade endpoints (WHALE-01)
- Flag markets where multiple large traders buy same direction (WHALE-02)
- Whale signal feeds into composite score with configurable weight (WHALE-03)

### Composite Scoring
- Combine AI edge, confidence level, and whale alignment into composite score
- Configurable weights via RulesConfig
- Score used for ranking recommendations; rules engine handles pass/fail

### Rules Engine
- Evaluates against RulesConfig (min edge, min confidence, max position %, max open positions, min liquidity, min hours to expiry, price bounds, trade size bounds)
- Returns structured PASS/FAIL with explanation for each failed rule
- Position sizing via 0.25x fractional Kelly Criterion, capped at max_trade_size

### Claude's Discretion
- Exact JSON schema for Claude's probability response
- System prompt wording and persona tuning
- How to parse and validate Claude Code task output
- Whale trade detection query strategy (polling interval, lookback window)
- Composite score formula and default weights
- Error handling for Claude Code task failures

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `scout.config.RulesConfig` — already defines min_edge (0.05), position limits, trade size bounds ($5-$50), filter thresholds
- `scout.config.Settings` — has anthropic_api_key field that should be removed or made optional
- `scout.models.Market` / `scout.models.TokenPrice` — Pydantic models for API data
- `scout.retry.with_retry` — async retry decorator with exponential backoff
- `scout.clients.gamma` / `scout.clients.clob` — typed API clients for Polymarket

### Established Patterns
- Async httpx for API calls with retry decorator
- Pydantic models for API response parsing (populate_by_name for flexible JSON)
- SQLAlchemy ORM with all domain tables already created (RecommendationRow, WhaleTradeRow, CalibrationLogRow)
- Dataclass-based config with env var overrides (SCOUT_* prefix)
- Skip-and-continue error handling (never crash the pipeline)

### Integration Points
- `scout.db.models.RecommendationRow` — where Claude's analysis results land
- `scout.db.models.WhaleTradeRow` — where whale trades are stored
- `scout.clients.clob` — CLOB API client for whale trade detection
- `scout.config.RulesConfig` — rules engine reads from this
- Static prompt files in `prompts/` directory (new)
- CLI entry points for `scout export-candidates` and `scout import-recommendations` (new)

</code_context>

<specifics>
## Specific Ideas

- "Claude Code IS the AI brain" — leverage Max plan to avoid all API costs
- Two independent estimates (Sonnet + Opus) without sharing reasoning gives strongest convergence signal
- Minimal context in blind phase (question + description + expiry only) to maximize independence of estimate
- Static prompts in git make it easy to iterate on prompt engineering without code changes
- CLI bridge keeps Python and Claude Code cleanly separated — each does what it's best at

</specifics>

<deferred>
## Deferred Ideas

- Multi-outcome market analysis — future iteration after v1 binary markets prove profitable
- Sonnet-sees-Opus or Opus-reviews-Sonnet hybrid approach — revisit if independent estimates don't converge enough
- Advanced prompt techniques (chain-of-thought, few-shot examples) — tune after baseline works

</deferred>

---

*Phase: 02-analysis-pipeline*
*Context gathered: 2026-03-29*
