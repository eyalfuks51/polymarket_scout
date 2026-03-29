# Polymarket Smart Scout

## What This Is

A research, recommendation, and paper trading system for Polymarket prediction markets. It scans active markets, uses Claude AI to estimate true probabilities, detects edges between AI estimates and market prices, and manages a virtual portfolio to validate the strategy before risking real money. Includes a React dashboard for visualization and Telegram notifications for real-time alerts.

## Core Value

Detect profitable edges in Polymarket by comparing AI probability estimates to market prices, and prove the strategy works through paper trading before going live.

## Requirements

### Validated

- ✓ Scan Polymarket via Gamma API for active markets meeting criteria (volume, liquidity, time to expiry) — Phase 1
- ✓ Track whale/large trader activity via CLOB API as an additional signal — Phase 2
- ✓ Analyze markets with Claude AI to estimate true probabilities and detect edges — Phase 2
- ✓ Combine signals (AI edge, confidence, whale activity) into composite scores — Phase 2
- ✓ Apply configurable rules engine to filter recommendations (min edge, min liquidity, position limits) — Phase 2
- ✓ Calculate position sizing using simplified Kelly Criterion — Phase 2
- ✓ Execute paper trades automatically when recommendations pass rules — Phase 3
- ✓ Manage virtual portfolio with balance tracking, position management, and P&L calculation — Phase 3
- ✓ Update positions with current market prices and mark resolved markets — Phase 3

### Active

- [ ] Send Telegram notifications for new recommendations
- [ ] Send daily Telegram digest with portfolio performance (P&L, win rate, ROI)
- [ ] Serve data via FastAPI backend API
- [ ] Display scanned markets with edge scores in React dashboard
- [ ] Display active recommendations and history in dashboard
- [ ] Display paper portfolio P&L tracker in dashboard
- [ ] Display performance chart over time in dashboard
- [ ] Display whale activity in dashboard
- [ ] Provide CLI scripts for one-off scans and daily automated runs

### Out of Scope

- Live trading with real money — Phase 2, only after proven paper trading ROI
- OAuth/social login — not needed for a personal tool
- Mobile app — localhost dashboard is sufficient
- OpenAI integration — Claude API only
- PostgreSQL — SQLite is sufficient for MVP
- Backtesting historical data — refinement phase

## Context

- Polymarket's Gamma API is fully public (no auth needed) for market data
- CLOB API read endpoints are also public (order book, prices, trades)
- The official `Polymarket/agents` repo and `py-clob-client` are Python-based, making Python the natural choice
- This is a personal tool for a beginner Polymarket trader wanting data-driven decisions
- Target is at least 2-4 weeks of paper trading before considering live trades
- Running on Windows with Claude Code

## Constraints

- **Platform**: Windows 11 — all paths use `pathlib`, all scripts work in PowerShell
- **Tech stack**: Python 3.12+ backend, React + Vite + Tailwind + Recharts frontend, SQLite via SQLAlchemy, FastAPI
- **AI provider**: Claude API only (Anthropic SDK)
- **Notifications**: Telegram Bot (python-telegram-bot)
- **Security**: No private keys in code/git, .env only, Phase 1 is entirely read-only
- **Code quality**: Full type hints on all functions, Python logging module for all significant operations, try/except with retry logic on all API calls
- **Budget**: Paper starting balance $200, configurable risk parameters via dataclass

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Python over Node.js | Official Polymarket SDK is Python, data science ecosystem, AI library support | — Pending |
| SQLite over PostgreSQL | Zero external deps, single file, perfect for personal MVP on Windows | — Pending |
| Claude API only (no OpenAI) | Simpler implementation, consistent analysis quality | — Pending |
| Include whale tracker in v1 | Additional signal source strengthens recommendations | — Pending |
| Modular rules engine with dataclass params | Easy to tune strategy without code changes | — Pending |

---
*Last updated: 2026-03-29 after Phase 3*
