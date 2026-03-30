# Polymarket Smart Scout

## What This Is

A research, recommendation, and paper trading system for Polymarket prediction markets. Scans active markets via Gamma API, uses two-tier Claude AI analysis (Sonnet scan + Opus deep dive) with price-blind prompts to estimate true probabilities, detects edges against market prices, tracks whale activity for composite signals, and manages a virtual portfolio to validate the strategy. Includes parallel analysis (3 concurrent markets), daily position re-evaluation agent with Telegram alerts for material shifts, a React dark-mode trading dashboard, and Telegram notifications.

## Core Value

Detect profitable edges in Polymarket by comparing AI probability estimates to market prices, and prove the strategy works through paper trading before going live.

## Requirements

### Validated

- ✓ Scan Polymarket via Gamma API for active markets meeting criteria (volume, liquidity, time to expiry) — v1.0
- ✓ Track whale/large trader activity ($10K+ trades) via CLOB API as an additional signal — v1.0
- ✓ Analyze markets with two-tier Claude AI (price-blind prompts) to estimate true probabilities — v1.0
- ✓ Enrich market context with web search before AI analysis — v1.0
- ✓ Combine signals (AI edge, confidence, whale activity) into composite scores — v1.0
- ✓ Apply configurable rules engine to filter recommendations (min edge, min liquidity, position limits) — v1.0
- ✓ Calculate position sizing using 0.25x fractional Kelly Criterion — v1.0
- ✓ Execute paper trades automatically when recommendations pass rules — v1.0
- ✓ Manage virtual portfolio ($200 starting) with balance tracking, position management, and P&L calculation — v1.0
- ✓ Model slippage (1-3 cent impact) for realistic paper trading — v1.0
- ✓ Update positions with current market prices and settle resolved markets — v1.0
- ✓ Store portfolio snapshots for time-series performance tracking — v1.0
- ✓ Log AI estimates vs outcomes for calibration metrics — v1.0
- ✓ Send Telegram notifications for new recommendations — v1.0
- ✓ Send daily Telegram digest with portfolio performance — v1.0
- ✓ FastAPI backend serving markets, recommendations, portfolio, performance data — v1.0
- ✓ POST /api/scan trigger with background task and conflict guard — v1.0
- ✓ React dashboard: markets table, recommendations panel, portfolio P&L chart — v1.0
- ✓ React dashboard: whale panel, calibration chart, scan button — v1.0
- ✓ CLI scripts for one-off scans and daily automated runs — v1.0
- ✓ APScheduler daemon for unattended daily execution — v1.0

- ✓ Trade guard clauses: duplicate position prevention + zero-size trade rejection — v1.1 Phase 10
- ✓ Prompt de-anchoring: AI estimates independent of market prices — v1.1 Phase 10
- ✓ Parallel analysis: 3x scan speed via semaphore-gated concurrency — v1.1 Phase 11
- ✓ Whale tracker restoration: fixed timestamp units, field mapping, lowered threshold — v1.1 Phase 12
- ✓ Position re-evaluation agent: daily re-assessment against fresh news with Telegram alerts — v1.1 Phase 13

### Active

None — v1.1 milestone complete. Next milestone TBD.

### Out of Scope

- Live trading with real money — must prove paper trading ROI first (92.4% of Polymarket wallets are unprofitable)
- OAuth/social login — personal tool, no auth needed
- Mobile app — localhost dashboard sufficient
- OpenAI integration — Claude API only per project decision
- PostgreSQL — SQLite sufficient for personal MVP
- Real-time WebSocket streaming — batch scanning every 15-30 min sufficient for prediction market edges
- Multi-model AI ensemble — tripled cost, one well-prompted model beats three mediocre ones
- Copy trading / auto-follow whales — chasing entries after price moved negates edge
- Cross-platform arbitrage (Kalshi) — legal review required
- Social/sentiment analysis — high noise, low signal, already priced in

## Context

Shipped v1.0 with ~9,600 LOC Python + React/TypeScript dashboard.
v1.1 hardened production behavior and added intelligence features (4 phases, 5 plans).
Tech stack: Python 3.12, SQLAlchemy + SQLite (WAL), FastAPI, React + Vite + Tailwind v4 + Recharts, Claude API (Anthropic SDK).
Built in 2 days (2026-03-28 → 2026-03-30), 9 phases for v1.0 + 4 phases for v1.1.
Two-tier AI: Sonnet for initial scan, Opus for deep analysis (max 5 tier-2 per run).
Position re-eval agent: independent CLI process (`scout reeval`) with Sonnet-tier analysis.
Known tech debt: slippage model parameters not validated against real order book depth; dual-session pattern in daily pipeline.

## Constraints

- **Platform**: Windows 11 — all paths use `pathlib`, all scripts work in PowerShell
- **Tech stack**: Python 3.12+ backend, React + Vite + Tailwind + Recharts frontend, SQLite via SQLAlchemy, FastAPI
- **AI provider**: Claude API only (Anthropic SDK)
- **Notifications**: Telegram Bot (python-telegram-bot)
- **Security**: No private keys in code/git, .env only
- **Code quality**: Full type hints on all functions, Python logging module, try/except with retry on all API calls
- **Budget**: Paper starting balance $200, configurable risk parameters via dataclass

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Python over Node.js | Official Polymarket SDK is Python, data science ecosystem | ✓ Good |
| SQLite over PostgreSQL | Zero external deps, single file, perfect for personal MVP on Windows | ✓ Good |
| Claude API only (no OpenAI) | Simpler implementation, consistent analysis quality | ✓ Good |
| Include whale tracker in v1 | Additional signal source strengthens recommendations | ✓ Good |
| Modular rules engine with dataclass params | Easy to tune strategy without code changes | ✓ Good |
| Two-tier AI (Sonnet scan + Opus deep) | Cost control: max 5 Opus calls per run; Sonnet filters first | ✓ Good |
| Price-blind prompt design | Prevents AI anchoring on market price; more independent estimates | ✓ Good |
| Tailwind v4 CSS-first config | No tailwind.config.js needed; @import 'tailwindcss' + vite plugin | ✓ Good |
| SQLAlchemy event listener for WAL pragma | Ensures WAL mode on every connection without manual post-connect | ✓ Good |
| FastAPI BackgroundTasks for scan | Non-blocking POST /scan; avoids asyncio.create_task lifecycle issues | ✓ Good |
| execute_trade returns None for skips | Callers handle None instead of catching exceptions for skip conditions | ✓ Good |
| SCOUT_MAX_PARALLEL as env var | Operational tuning knob (not in RulesConfig), default 3 | ✓ Good |
| Popen for concurrent subprocesses | Kill-on-cancel in concurrent context; subprocess.run can't be cancelled | ✓ Good |
| _invoke_reeval returns raw dict | Captures news_summary field not in ClaudeAnalysis dataclass | ✓ Good |
| Optional notifier injection | evaluate_all_open(notifier=None) — no Telegram config = no crash | ✓ Good |

---
*Last updated: 2026-03-30 after v1.1 milestone complete*
