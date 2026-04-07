# Polymarket Scout v2.1

## What This Is

A prediction market edge-detection system for Polymarket focused on politics/geopolitics markets. Uses multi-agent adversarial debate (not naive single-prompt probability estimates) to produce calibrated fair value estimates, then trades when structural edge criteria are met. Paper trading first, live trading only after proven ROI.

## Core Value

Generate alpha on Polymarket by combining empirical base rates with bounded LLM adjustments through adversarial debate, applying strict structural filters and disciplined position sizing.

## Stack

| Layer | Tech |
|-------|------|
| Backend | Python 3.12+, SQLAlchemy + SQLite (WAL) |
| AI | Claude API — Sonnet 4.6 for scanning, Opus 4.6 for deep adversarial analysis |
| Market Data | Polymarket Gamma API + CLOB API |
| Notifications | Telegram Bot (python-telegram-bot) |
| API | FastAPI |
| Frontend | React + Vite + Tailwind v4 + Recharts |
| CLI | `py` command via `__main__.py` entry point |
| Platform | Windows 11, pathlib for all paths |

## Key Architectural Decisions

### 1. Politics/Geopolitics Focus Only
Filter markets to political/geopolitical categories. These have the most analyzable information asymmetries and the best base rate data. Sports, crypto, entertainment markets are out of scope — different dynamics, less LLM advantage.

### 2. Multi-Agent Adversarial Debate (Not Single Naive Prompts)
v1.0 used a single Claude call to estimate probability. v2.0 uses adversarial prompting:
- **Bull agent**: argues for YES outcome
- **Bear agent**: argues for NO outcome
- **Synthesizer**: weighs arguments, produces final estimate with confidence interval

This prevents single-model bias, forces consideration of both sides, and produces more calibrated estimates. The debate transcript becomes an auditable reasoning chain.

### 3. Fair Value = Empirical Base Rate +/- Bounded LLM Adjustment (Max +/-10pp)
The LLM does NOT produce the probability from scratch. Instead:
1. Compute empirical base rate from historical data, reference classes, polls, prediction market history
2. LLM analyzes current context and argues for adjustment
3. Adjustment is hard-capped at +/-10 percentage points from base rate
4. Final fair value = base_rate + clamped_adjustment

This prevents hallucinated probabilities and anchors estimates in reality.

### 4. Quarter-Kelly Position Sizing, Max 5% Bankroll
- Kelly fraction = (edge * (1 - implied_prob)) / (payout - 1) for binary markets
- Apply 0.25x Kelly (quarter-Kelly) for conservative sizing
- Hard cap: no single position > 5% of bankroll
- This survived from v1.0 but is now more important with real edge detection

### 5. Structural Filters (Pre-Analysis Gate)
Markets must pass ALL filters before any AI analysis runs:
- **Probability band**: 10-90% (no near-certainties, they're already priced)
- **Liquidity floor**: >$50K volume (can actually enter/exit)
- **Time horizon**: 7-90 days to resolution (too short = no edge development, too long = too much uncertainty)
- **Minimum edge**: 3 percentage points between fair value and market price
- **Category**: politics/geopolitics only

### 6. Calibration Loop (Built in v1.0/v1.1, Enhanced in v2.0)
Track AI estimates vs outcomes. Compute Brier scores. Use calibration data to:
- Adjust confidence intervals
- Identify systematic biases (e.g., consistently overconfident on incumbent markets)
- Feed calibration metrics back into the synthesizer prompt

## Prior Work (v1.0 + v1.1)

Shipped ~9,600 LOC across 13 phases. Key infrastructure that v2.0 builds on:
- Gamma API scanner with filtering
- Two-tier Claude analysis (Sonnet scan + Opus deep)
- Paper trading engine with Kelly sizing
- Whale tracker via CLOB API
- Position re-evaluation agent
- Calibration logging infrastructure
- FastAPI + React dashboard
- Telegram notifications
- CLI entry point (`scout` commands)

## Shipped: v2.1 Domain Specialization Engine

**Shipped:** 2026-04-07

**What was delivered:**
- DomainProfile @dataclass + get_domain_profile(slug) registry — 106 politics slugs mapped
- Politics expert profile with stage-specific base rates, procedural guidance, polling calibration
- Auto-injection into context_engine + all 3 debate agents via analyze_market pipeline
- Per-category base rate calibration with 20-sample fallback to global table
- Fail-closed spread filter: spread=None rejects (execution integrity)
- `scout domain show <name>` CLI for prompt inspection + per-domain scan breakdown

**Tech debt carried forward:**
- scan_markets domain_profile injection deferred (analyze_market only wired)
- TQG-01/TQG-02 and DAP-01/DAP-02 not in formal REQUIREMENTS.md (implemented, undocumented)
- 4 CLI rendering items need live human verification (Rich ANSI, not testable non-interactively)
- Pre-existing test failures in test_rules.py, test_pipeline.py, test_bridge.py, test_context_engine.py

## Current Milestone: v3.0 Observability & Operational Maturity

**Goal:** Make paper trade performance visible in the dashboard and close the v2.0 portfolio lifecycle gap (MTM, settlement, snapshots).

**Target features:**
- Paper trade performance panel in React dashboard (table + KPI cards)
- Domain performance & calibration chart (Brier scores, scatter plot)
- v2.0 mark-to-market + settlement (daily runner)
- v2.0 portfolio snapshots + Telegram digest

## Constraints

- **No live trading** until paper trading proves positive ROI over 30+ trades
- **No real money** flows through the system
- **Claude API only** — no OpenAI, no local models
- **SQLite only** — no PostgreSQL
- **.env for secrets** — no keys in code/git
- **Full type hints** on all new functions
- **Windows-compatible** paths and commands

---
*Last updated: 2026-04-07 after v3.0 milestone started*
