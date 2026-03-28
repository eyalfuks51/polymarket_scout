# Phase 1: Foundation - Context

**Gathered:** 2026-03-28
**Status:** Ready for planning

<domain>
## Phase Boundary

Project scaffold with typed Polymarket API clients (Gamma + CLOB) and a persistent SQLite database with WAL mode. Every downstream phase receives clean, typed data and writes to a properly configured database. No analysis, no trading, no UI.

</domain>

<decisions>
## Implementation Decisions

### Market Filtering Defaults
- Min volume 24h: $10,000 (lower threshold for more opportunities with small bankroll)
- Min liquidity: $5,000
- Min hours to expiry: 24h
- Max price: 0.92 (no near-certainties)
- Min price: 0.08 (no dust/dead markets)
- All configurable via `RulesConfig` dataclass with .env overrides

### Database Schema
- Create all tables upfront in Phase 1 (markets, recommendations, trades, positions, portfolio_snapshots, calibration_logs, whale_trades, market_snapshots)
- SQLAlchemy ORM models for all tables
- Use Polymarket's native `condition_id` as primary key for markets
- All timestamps stored as UTC
- WAL mode enabled at database creation

### Data Freshness & Storage
- Markets table holds latest snapshot (overwrite on each scan)
- Separate `market_snapshots` table logs each scan's prices for trend analysis
- Keep all data forever — never delete resolved/expired markets (needed for calibration)
- Simple in-memory TTL cache (5 min) on Gamma API responses for dev/test loops

### API Resilience
- Exponential backoff retry: 1s, 2s, 4s — max 3 attempts
- Log failures, skip failed market/endpoint, continue scan — never crash the pipeline

### Configuration
- Strict separation: secrets in .env only (API keys, tokens), strategy params as Python dataclass defaults
- `RulesConfig` dataclass with sensible defaults, overridable via .env vars
- .env.example documents all keys; .env gitignored

### Logging
- Console output at INFO level + rotating log file at DEBUG level
- Log files in project `logs/` directory (gitignored), rotating at 5MB
- All significant operations logged via Python logging module

### Claude's Discretion
- Exact project package structure and module organization
- SQLAlchemy model field types and relationship definitions
- httpx client configuration details (timeouts, connection pools)
- TTL cache implementation approach
- Exact retry decorator implementation

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- None — greenfield project, no existing code

### Established Patterns
- None yet — Phase 1 establishes the patterns all other phases follow

### Integration Points
- Gamma API (public, no auth): market listing and filtering
- CLOB API (public, no auth): `/midpoint` and `/prices` endpoints for pricing
- SQLite database file: single source of truth for all downstream phases

</code_context>

<specifics>
## Specific Ideas

- Lower volume threshold ($10K not $50K) because small bankroll needs more market opportunities
- RulesConfig dataclass is the central config object — referenced by requirements across Phases 2-4
- Price bounds (0.08-0.92) prevent wasting analysis on markets with no edge potential

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope

</deferred>

---

*Phase: 01-foundation*
*Context gathered: 2026-03-28*
