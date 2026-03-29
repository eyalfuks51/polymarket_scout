# Phase 7: React Dashboard - Context

**Gathered:** 2026-03-29
**Status:** Ready for planning

<domain>
## Phase Boundary

Visual dashboard showing scanned markets, active recommendations, paper portfolio performance, whale activity, and AI calibration accuracy. Consumes the Phase 6 FastAPI backend (localhost:8000). No data writes except triggering a scan via POST /api/scan.

</domain>

<decisions>
## Implementation Decisions

### Page Layout
- Single scrollable page — no tabs, no sidebar, no routing
- Portfolio-first ordering (top to bottom):
  1. Header with app title + scan trigger button
  2. Portfolio summary stat cards row (balance, unrealized P&L, realized P&L, ROI%, win rate)
  3. Two-column row: P&L line chart (Recharts) | Calibration chart
  4. Active recommendations panel
  5. Markets table (full width, all scanned markets)
  6. Two-column row: Whale activity panel | Open positions panel

### Portfolio Summary
- Horizontal row of 4-5 stat cards at the top
- Each card: label + large number
- P&L values colored green (profit) / red (loss)

### Markets Table
- Show ALL scanned markets, not just those with edges
- Rows with positive edges get green highlight/badge — visually distinguishable per requirement DASH-01
- Sortable by edge column so user can focus on opportunities
- Columns: question (truncated), YES price, edge, volume, liquidity

### Visual Theme — Dark + Trading Terminal
- Dark background: slate-900 (#0f172a)
- Card backgrounds: slate-800 (#1e293b)
- Text: slate-50 (#f8fafc)
- Borders: slate-700 (#334155)
- Trading terminal density: compact rows, small font, minimal whitespace, monospace for prices
- Badge/pill indicators for status and confidence

### Color System
- Accent/primary: blue-500 (#3b82f6), hover blue-600 (#2563eb)
- Chart line: blue-400 (#60a5fa)
- Profit: green-500 (#22c55e)
- Loss: red-500 (#ef4444)
- Neutral: slate-400 (#94a3b8)

### Badges & Pills
- Confidence: HIGH = green pill, MEDIUM = yellow pill, LOW = gray pill
- Recommendation status: active = blue pill, resolved-win = green pill, resolved-loss = red pill
- Edge badge on market rows with positive edge

### Claude's Discretion
- Data refresh strategy (auto-polling interval or manual refresh button)
- Table sorting/filtering implementation
- Chart time range controls (if any)
- Expandable rows for recommendation reasoning
- Empty state designs for each panel
- Exact component library choices (headless UI, custom components, etc.)
- Responsive breakpoints and mobile behavior
- Scan button loading/progress indicator design

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `scout/api/routes.py` — 7 endpoints with Pydantic response models defining exact data shapes:
  - `MarketOut`: condition_id, question, category, volume_24h, liquidity, end_date, yes_price, no_price, edge
  - `RecommendationOut`: id, condition_id, question, side, ai_probability, market_price, edge, confidence, reasoning, composite_score, status, created_at
  - `PortfolioOut`: balance, unrealized_pnl, realized_pnl, roi, win_rate, open_positions[]
  - `SnapshotOut`: id, balance, unrealized_pnl, realized_pnl, roi, win_rate, open_positions, snapshot_at
  - `PerformanceOut`: win_rate, avg_edge, roi, total_trades, calibration_buckets[]
  - `WhaleTradeOut`: id, condition_id, question, token_id, side, size_usd, price, detected_at
- POST /api/scan returns 202 with run_id; GET /api/scan/{run_id}/status for progress

### Established Patterns
- CORS configured for localhost:5173 (Vite default)
- Bare JSON arrays from all list endpoints — no envelope, no pagination
- Each endpoint returns joined data (market question included in recommendations, whales, positions)
- CalibrationBucketOut has label, count, avg_predicted, avg_actual, calibration_error — ready for chart rendering

### Integration Points
- Base URL: http://localhost:8000/api
- All GET endpoints are synchronous and fast (small data volumes)
- POST /api/scan is async — poll /api/scan/{run_id}/status for completion
- Frontend project: Vite dev server at localhost:5173

</code_context>

<specifics>
## Specific Ideas

- Trading terminal aesthetic: dense, numbers-forward, Bloomberg-lite feel — not a modern SaaS dashboard
- Monospace font for all price/number columns
- The dashboard is a monitoring tool — you glance at it to check strategy health, not interact heavily
- All markets visible with edge markets highlighted — gives context for the system's filtering

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope

</deferred>

---

*Phase: 07-react-dashboard*
*Context gathered: 2026-03-29*
