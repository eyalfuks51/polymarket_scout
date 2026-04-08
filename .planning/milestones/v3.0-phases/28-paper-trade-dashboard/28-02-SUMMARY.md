---
phase: 28-paper-trade-dashboard
plan: "02"
subsystem: dashboard
tags: [react, typescript, recharts, paper-trades, dashboard]
dependency_graph:
  requires: [28-01]
  provides: [PaperTradesPanel, paper-trades-ui]
  affects: [dashboard/src/App.tsx]
tech_stack:
  added: []
  patterns: [react-query-useQuery, recharts-ScatterChart, tailwind-compact-density]
key_files:
  created:
    - dashboard/src/components/PaperTradesPanel.tsx
  modified:
    - dashboard/src/types/api.ts
    - dashboard/src/api/client.ts
    - dashboard/src/App.tsx
decisions:
  - PaperTradesPanel uses two separate React Query hooks: one unfiltered stats query for KPIs/domain table/scatter, one filtered trades query for the trade table
  - Filter state kept in local useState — no URL params or global state needed for this use case
  - Calibration scatter uses Recharts ScatterChart with dataKey="predicted"/"actual" to match backend CalibrationPointOut shape directly
metrics:
  duration: "2 min"
  completed_date: "2026-04-07"
  tasks_completed: 2
  files_changed: 4
requirements: [DASH-01, DASH-02, DASH-03, DASH-04, DASH-05]
---

# Phase 28 Plan 02: PaperTradesPanel Dashboard Component Summary

**One-liner:** Full PaperTradesPanel React component (281 LOC) wiring v2.0 paper trade data to dashboard via KPI cards, filterable trade table, per-domain performance table, and calibration scatter plot.

## What Was Built

Task 1 added four TypeScript interfaces (`PaperTradeOut`, `CalibrationPointOut`, `DomainStatsOut`, `PaperTradesStatsOut`) to `types/api.ts` matching the backend contracts from 28-01. Two new methods — `api.paperTrades(params?)` and `api.paperTradesStats()` — were added to `client.ts` with query-string construction for domain/status filters.

Task 2 created `PaperTradesPanel.tsx` (281 lines) with:
- **KPI row:** 4 StatCard components (win rate, total ROI, total P&L, open trade count) using `stats` query data
- **Filter controls:** Domain dropdown (populated from `stats.per_domain`) and status dropdown (open/resolved/all), both driving instant re-query via React Query key change
- **Trade table:** 8-column table with `TradeRow` sub-component showing market question, domain, side, edge, entry price, calibrated prob, P&L (colored green/red), and status badge
- **Per-domain table:** `DomainRow` sub-component with Brier score, win rate, avg edge per domain
- **Calibration scatter:** Recharts `ScatterChart` with diagonal reference line, empty-state for <2 data points
- App.tsx updated to import and mount `PaperTradesPanel` as Row 8

TypeScript compiled cleanly (`npx tsc --noEmit` — no output = no errors).

## Commits

| Task | Commit | Message |
|------|--------|---------|
| 1    | 289ff90 | feat(28-02): add PaperTrade TypeScript types and API client methods |
| 2    | be93cbd | feat(28-02): build PaperTradesPanel component and mount in App.tsx |

## Deviations from Plan

None — plan executed exactly as written.

## Self-Check: PASSED

Files verified:
- dashboard/src/components/PaperTradesPanel.tsx — FOUND (281 lines)
- dashboard/src/types/api.ts — FOUND (contains PaperTradeOut)
- dashboard/src/api/client.ts — FOUND (contains paperTrades)
- dashboard/src/App.tsx — FOUND (contains PaperTradesPanel)

Commits verified:
- 289ff90 — FOUND
- be93cbd — FOUND
