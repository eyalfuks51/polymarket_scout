# Milestones

## v3.0 Observability & Operational Maturity (Shipped: 2026-04-08)

**Phases completed:** 2 phases (28-29), 4 plans, 8 tasks
**Timeline:** 1 day (2026-04-07 → 2026-04-08)
**Files modified:** 23 | **LOC:** +3,090 / -37
**Git range:** a1e104e → b3320a9

**Delivered:** Full paper trade observability in the React dashboard plus a live mark-to-market portfolio engine with automatic settlement, daily snapshots, and Telegram digest.

**Key accomplishments:**
1. FastAPI `/paper-trades` + `/paper-trades/stats` endpoints with domain_label additive migration and computed KPI aggregates (win rate, ROI, Brier score)
2. React PaperTradesPanel with filterable trade table, 4 KPI cards (win rate / total ROI / total P&L / open count), per-domain breakdown table, and calibration scatter plot (Recharts)
3. MTM engine (`run_mtm()`): fetches live CLOB midpoints for all open trades, updates `current_price` + `unrealized_pnl`, auto-settles resolved markets with realized P&L
4. Daily portfolio snapshot recorder: writes balance, unrealized P&L, realized P&L, ROI, win rate after each MTM run
5. Telegram portfolio digest: `format_portfolio_digest()` + `send_portfolio_digest()` auto-fires after `scout paper-mtm`
6. `scout paper-digest` CLI: instant read-only console portfolio summary from SQLite (no network calls)

---

## v2.1 Domain Specialization Engine (Shipped: 2026-04-07)

**Phases completed:** 6 phases (22-27), 9 plans
**Timeline:** 2 days (2026-04-06 → 2026-04-07)
**Commits:** 63 | **Files modified:** ~24 | **LOC:** +2,293 / -82
**Git range:** c07a8a7 → 9867e77

**Delivered:** Category-specific analysis engine that automatically applies domain expertise (politics profile with expert guidance strings) to relevant markets, with per-category base rate calibration, fail-closed execution guards, and a `scout domain show` CLI for prompt inspection.

**Key accomplishments:**
1. DomainProfile @dataclass + get_domain_profile(slug) registry covering all 106 politics category slugs — typed contract for domain specialization
2. Politics domain profile with expert-level guidance: stage-specific base rates (bills die in committee; cloture >80%), polling RMSE ~3pp, procedural friction/momentum signals for bear/bull/calibrator agents
3. Domain profile auto-injected into context_engine + all 3 debate agents via analyze_market pipeline (backward-compatible falsy-guard pattern; scan_markets intentionally deferred)
4. Category-filtered base rate computation: `scout base-rates show --category <slug>` with automatic 20-sample fallback to global table per bucket
5. Fail-closed spread filter: spread=None now rejects instead of passing — no CLOB data means execution cannot be confirmed (Phase 26 bonus)
6. `scout domain show <name>` CLI command for prompt inspection + per-domain breakdown table in `scout scan` Rich output (Phase 27 bonus)

---

## v1.1 Self-Improving Intelligence & Production Hardening (Shipped: 2026-03-30)

**Phases completed:** 4 phases, 5 plans
**Timeline:** 1 day (2026-03-30)
**Commits:** 29 | **Files modified:** 40
**LOC:** +5,463 / -1,240
**Git range:** feat(10-01) → feat(13-02)

**Delivered:** Hardened production trading behavior, 3x faster scan speed, restored whale signal, and added autonomous daily position re-evaluation with Telegram alerts.

**Key accomplishments:**
1. Trade guard clauses: duplicate position prevention + zero-size trade rejection
2. Prompt de-anchoring: AI estimates independent of market prices (CONSTRAINTS section)
3. Parallel Tier 1 analysis: 3x scan speed via semaphore-gated asyncio concurrency
4. Whale tracker restoration: fixed timestamp ms/s bug + field name mapping (100 trades, $1.4M volume)
5. Position re-evaluation agent: daily Claude-powered re-assessment of open positions against fresh news
6. Telegram alerts for material probability shifts (>10pp) with news evidence summary

---

## v1.0 MVP (Shipped: 2026-03-30)

**Phases completed:** 9 phases, 19 plans
**Timeline:** 2 days (2026-03-28 → 2026-03-30)
**Commits:** 110 | **Files modified:** 160
**LOC:** ~9,600 Python + React/TypeScript dashboard
**Git range:** feat(01-02) → feat(09-01)

**Delivered:** A complete prediction market research and paper trading system that scans Polymarket, analyzes markets with Claude AI, executes paper trades, and provides a real-time React dashboard and Telegram notifications.

**Key accomplishments:**
1. Polymarket API clients (Gamma + CLOB) with typed models, caching, and retry logic
2. Two-tier Claude AI analysis pipeline with price-blind prompts to prevent anchoring bias
3. Paper trading engine with Kelly sizing, slippage modeling, and automated P&L tracking
4. CLI with daily pipeline orchestration and APScheduler daemon
5. Telegram bot notifications for real-time alerts and daily digests
6. React dark-mode trading dashboard with markets table, P&L charts, whale panel, and calibration visualization

---

