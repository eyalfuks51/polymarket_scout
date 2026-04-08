---
phase: 28-paper-trade-dashboard
verified: 2026-04-07T00:00:00Z
status: passed
score: 12/12 must-haves verified
re_verification: false
---

# Phase 28: Paper Trade Dashboard Verification Report

**Phase Goal:** Users can see v2.0 paper trade performance in the React dashboard with KPI summaries, per-domain breakdown, and calibration visualization
**Verified:** 2026-04-07
**Status:** PASSED
**Re-verification:** No — initial verification

---

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | GET /api/paper-trades returns all paper trades with domain_label, P&L, edge, and status fields | VERIFIED | `routes.py:633–648` — endpoint returns `PaperTradeOut[]` constructed by `_row_to_paper_trade_out()` which maps all required fields including computed `status` |
| 2 | GET /api/paper-trades?domain=politics returns only trades with domain_label=politics | VERIFIED | `routes.py:641–642` — `q.filter(PaperTradeLogRow.domain_label == domain)` when domain param is set |
| 3 | GET /api/paper-trades?status=open returns only unresolved trades | VERIFIED | `routes.py:643–646` — filters `actual_outcome.is_(None)` for "open", `.isnot(None)` for "resolved" |
| 4 | GET /api/paper-trades/stats returns win_rate, total_roi, total_pnl, open_count KPI fields | VERIFIED | `routes.py:706–713` — `PaperTradesStatsOut` returned with all four KPI fields computed from DB |
| 5 | GET /api/paper-trades/stats returns per_domain list with brier_score, win_rate, avg_edge, trade_count per domain | VERIFIED | `routes.py:668–693` — per-domain loop produces `DomainStatsOut` with all five fields including Brier score (None if no resolved trades) |
| 6 | GET /api/paper-trades/stats returns calibration_scatter list with predicted and actual fields | VERIFIED | `routes.py:695–704` — one `CalibrationPointOut(predicted=..., actual=...)` per resolved trade |
| 7 | Dashboard shows a PaperTradesPanel section below the existing layout rows | VERIFIED | `App.tsx:97–98` — `<PaperTradesPanel />` mounted as Row 8 after TokenUsagePanel |
| 8 | PaperTradesPanel renders 4 KPI cards: win rate, total ROI, total P&L, open trade count | VERIFIED | `PaperTradesPanel.tsx:101–122` — four `StatCard` components with correct labels and values from `stats` query |
| 9 | PaperTradesPanel renders a trade table with 8 required columns | VERIFIED | `PaperTradesPanel.tsx:162–180` — table headers: Market, Domain, Side, Edge, Entry, Cal.Prob, P&L, Status; `TradeRow` renders all fields |
| 10 | User can filter the trade table by domain and status and table updates without page reload | VERIFIED | `PaperTradesPanel.tsx:71–90` — `useState` for both filters; filter change updates `queryKey` triggering React Query refetch; `tradeParams` passed to `api.paperTrades()` |
| 11 | PaperTradesPanel renders a per-domain performance table (domain, trades, win rate, avg edge, Brier score) | VERIFIED | `PaperTradesPanel.tsx:184–209` — `DomainRow` sub-component with all five columns; empty-state when no data |
| 12 | PaperTradesPanel renders a calibration scatter plot with a diagonal reference line | VERIFIED | `PaperTradesPanel.tsx:212–277` — Recharts `ScatterChart` with `dataKey="predicted"/"actual"` and `ReferenceLine segment={[{x:0,y:0},{x:1,y:1}]}`; empty-state when fewer than 2 data points |

**Score:** 12/12 truths verified

---

## Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `scout/db/models.py` | `PaperTradeLogRow` with `domain_label` column | VERIFIED | Line 205: `domain_label: Mapped[str] = mapped_column(String, nullable=False, default="General")` — placed after `recommendation` field |
| `scout/db/engine.py` | Migration guard adding domain_label to existing DBs | VERIFIED | `_migrate_paper_trade_logs()` + `_run_migrations()` with `_migrations_applied` process-level guard; called from both `get_session()` and `init_db()` |
| `scout/paper_trader.py` | `log_buy_signal` populates `domain_label` from `get_domain_profile` | VERIFIED | Line 28: `from scout.domain_registry import get_domain_profile`; line 112: `domain_label = get_domain_profile(market.category or "").display_name`; line 125: `domain_label=domain_label` in constructor |
| `scout/api/routes.py` | GET /paper-trades and GET /paper-trades/stats endpoints | VERIFIED | Both endpoints present at lines 633 and 651; Pydantic models `PaperTradeOut`, `DomainStatsOut`, `CalibrationPointOut`, `PaperTradesStatsOut` defined at lines 256–296 |
| `dashboard/src/types/api.ts` | `PaperTradeOut`, `PaperTradesStatsOut`, `DomainStatsOut`, `CalibrationPointOut` interfaces | VERIFIED | All four interfaces present at lines 136–177; fields match backend contracts exactly |
| `dashboard/src/api/client.ts` | `api.paperTrades()` and `api.paperTradesStats()` methods | VERIFIED | Lines 70–79; `paperTrades()` builds query string from `domain`/`status` params; types imported at lines 10–11 |
| `dashboard/src/components/PaperTradesPanel.tsx` | Full panel: KPI cards + filters + trade table + domain table + scatter plot | VERIFIED | 281 lines (exceeds 150-line min); all sub-components implemented; no stubs or placeholders |
| `dashboard/src/App.tsx` | `PaperTradesPanel` mounted in layout | VERIFIED | Line 14: import; line 98: `<PaperTradesPanel />` as Row 8 |

---

## Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `scout/api/routes.py` | `scout/db/models.py:PaperTradeLogRow` | SQLAlchemy query on `paper_trade_logs` table | WIRED | `PaperTradeLogRow` imported at line 18; used in queries at lines 640, 642, 644, 646, 647, 656, 669 |
| `scout/paper_trader.py` | `scout/domain_registry.py:get_domain_profile` | `get_domain_profile(market.category or "").display_name` | WIRED | Imported line 28; called line 112; result stored as `domain_label` and passed to constructor line 125 |
| `dashboard/src/components/PaperTradesPanel.tsx` | `dashboard/src/api/client.ts` | `useQuery` with `api.paperTradesStats` and `api.paperTrades()` | WIRED | Lines 75–79: stats query; lines 86–90: trades query; filter params passed correctly |
| `dashboard/src/App.tsx` | `dashboard/src/components/PaperTradesPanel.tsx` | Import and JSX mount | WIRED | Line 14: `import { PaperTradesPanel } from './components/PaperTradesPanel'`; line 98: `<PaperTradesPanel />` |

---

## Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|-------------|-------------|--------|----------|
| DASH-01 | 28-01, 28-02 | User can view all v2.0 paper trades in the React dashboard showing P&L, edge at entry, domain, and resolution outcome | SATISFIED | Trade table in `PaperTradesPanel` shows all fields; API returns `pnl`, `edge`, `domain_label`, `actual_outcome` |
| DASH-02 | 28-01, 28-02 | User can filter the paper trade table by domain and status (open / resolved) | SATISFIED | Domain and status dropdowns in `PaperTradesPanel`; backend `GET /paper-trades` filters by `?domain=` and `?status=` params |
| DASH-03 | 28-01, 28-02 | User can see KPI summary cards: win rate, total ROI, total P&L, open trade count | SATISFIED | 4 `StatCard` components driven by `GET /paper-trades/stats` response |
| DASH-04 | 28-01, 28-02 | User can view a per-domain performance table showing Brier score, win rate, avg edge, trade count | SATISFIED | `DomainRow` table in `PaperTradesPanel`; `DomainStatsOut` from `stats.per_domain` |
| DASH-05 | 28-01, 28-02 | User can view a calibration scatter plot (predicted vs actual) with perfect-calibration reference line | SATISFIED | Recharts `ScatterChart` with `ReferenceLine segment={[{x:0,y:0},{x:1,y:1}]}` using `calibration_scatter` data |

**All 5 requirements satisfied. No orphaned requirements.**

---

## Anti-Patterns Found

No anti-patterns detected.

Scans performed across:
- `scout/db/models.py` — no stubs, no TODO/FIXME
- `scout/db/engine.py` — no stubs, no TODO/FIXME
- `scout/paper_trader.py` — no stubs, no TODO/FIXME
- `scout/api/routes.py` — no stubs, no TODO/FIXME
- `dashboard/src/types/api.ts` — note: line 154 has a JS-style inline comment (`// "open" or "resolved"`) inside a TypeScript interface. This is valid TypeScript syntax and `npx tsc --noEmit` confirms no compilation errors.
- `dashboard/src/api/client.ts` — no stubs
- `dashboard/src/components/PaperTradesPanel.tsx` — no stubs, no placeholder returns
- `dashboard/src/App.tsx` — no stubs

---

## Human Verification Required

### 1. Filter Dropdown Updates Table Without Page Reload

**Test:** Open dashboard at http://localhost:5173. Scroll to the V2.0 Paper Trades panel. Select "Open" from the status dropdown.
**Expected:** Trade table re-renders to show only open trades without a full page reload; trade count label updates.
**Why human:** React Query key-change triggering re-fetch is runtime behavior that cannot be verified statically.

### 2. Calibration Scatter Diagonal Reference Line Visible

**Test:** Ensure at least 2 resolved paper trades exist in the DB. Open dashboard and scroll to calibration scatter section of PaperTradesPanel.
**Expected:** Scatter plot renders with a dashed diagonal line from (0,0) to (1,1) representing perfect calibration.
**Why human:** Visual rendering of Recharts `ReferenceLine` with `segment` prop requires browser validation.

### 3. Per-Domain Table Populates from Real Data

**Test:** Run a scan to log new paper trades (or confirm existing trades have `domain_label` set). Open dashboard.
**Expected:** Per-domain table shows rows with domain names, non-zero trade counts, and numeric win rates.
**Why human:** Depends on runtime DB state and whether `domain_label` was backfilled for pre-migration trades (they will show as "General").

---

## Notes

- The migration guard in `engine.py` correctly handles both fresh DBs (create_all creates the table with domain_label) and existing DBs (ALTER TABLE adds the column). However, pre-existing paper trades will have `domain_label="General"` since they predated the migration — this is expected behavior noted in the 28-01-SUMMARY.
- The TypeScript interface comment `// "open" or "resolved"` on line 154 of `types/api.ts` is syntactically valid in TypeScript interfaces and passes the compiler cleanly.
- `PaperTradesPanel.tsx` is 281 lines, well above the 150-line minimum specified in the must_haves.

---

_Verified: 2026-04-07_
_Verifier: Claude (gsd-verifier)_
