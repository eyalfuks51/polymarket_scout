# Phase 7: React Dashboard - Research

**Researched:** 2026-03-29
**Domain:** React SPA, Recharts, TanStack Query, Tailwind CSS v4, Vite
**Confidence:** HIGH

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Page Layout**
- Single scrollable page — no tabs, no sidebar, no routing
- Portfolio-first ordering (top to bottom):
  1. Header with app title + scan trigger button
  2. Portfolio summary stat cards row (balance, unrealized P&L, realized P&L, ROI%, win rate)
  3. Two-column row: P&L line chart (Recharts) | Calibration chart
  4. Active recommendations panel
  5. Markets table (full width, all scanned markets)
  6. Two-column row: Whale activity panel | Open positions panel

**Portfolio Summary**
- Horizontal row of 4-5 stat cards at the top
- Each card: label + large number
- P&L values colored green (profit) / red (loss)

**Markets Table**
- Show ALL scanned markets, not just those with edges
- Rows with positive edges get green highlight/badge — visually distinguishable per requirement DASH-01
- Sortable by edge column so user can focus on opportunities
- Columns: question (truncated), YES price, edge, volume, liquidity

**Visual Theme — Dark + Trading Terminal**
- Dark background: slate-900 (#0f172a)
- Card backgrounds: slate-800 (#1e293b)
- Text: slate-50 (#f8fafc)
- Borders: slate-700 (#334155)
- Trading terminal density: compact rows, small font, minimal whitespace, monospace for prices
- Badge/pill indicators for status and confidence

**Color System**
- Accent/primary: blue-500 (#3b82f6), hover blue-600 (#2563eb)
- Chart line: blue-400 (#60a5fa)
- Profit: green-500 (#22c55e)
- Loss: red-500 (#ef4444)
- Neutral: slate-400 (#94a3b8)

**Badges & Pills**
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

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope
</user_constraints>

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| DASH-01 | Dashboard displays scanned markets table with edge scores, prices, volume, liquidity | TanStack Table v8 column sorting; Tailwind conditional row highlight via `edge > 0` check |
| DASH-02 | Dashboard displays active recommendations with AI reasoning and composite scores | TanStack Query useQuery for `/api/recommendations`; badge components for confidence/status |
| DASH-03 | Dashboard displays paper portfolio with open positions, unrealized P&L, balance | TanStack Query useQuery for `/api/portfolio`; stat card pattern; color-coded P&L values |
| DASH-04 | Dashboard displays performance chart (cumulative ROI over time) via Recharts | Recharts 3.x LineChart + ResponsiveContainer; useQuery for `/api/portfolio/history` |
| DASH-05 | Dashboard displays whale activity panel showing large trades and directional signals | TanStack Query useQuery for `/api/whales`; alignment badge (aligned/opposed/unknown) |
| DASH-06 | Dashboard displays AI calibration chart (predicted vs actual probability) | Recharts ScatterChart or LineChart with reference diagonal line; useQuery for `/api/performance` calibration_buckets |
| CAL-03 | Calibration chart shows AI-predicted probability buckets vs actual outcome frequency | ScatterChart with `avg_predicted` on X-axis, `avg_actual` on Y-axis; reference line at y=x for perfect calibration |
</phase_requirements>

---

## Summary

Phase 7 builds a single-page React dashboard that consumes the Phase 6 FastAPI backend (localhost:8000). The dashboard has no routing, no auth, and minimal interactivity — its primary value is visual monitoring of strategy health. All data flows from seven GET endpoints (plus one polling-based POST for scan triggering).

The stack is standard and well-understood: Vite + React + TypeScript for the project scaffold, Tailwind CSS v4 with the new Vite plugin for styling (no PostCSS config required), Recharts 3.x for the two charts (P&L line chart and calibration scatter chart), and TanStack Query v5 for data fetching with optional polling. TanStack Table v8 handles the markets table sorting without requiring a component library.

The key design constraint is the trading-terminal aesthetic: dark slate palette, monospace prices, dense compact rows. This is a pure monitoring tool — the user glances at it, not interacts heavily. This constraint shapes component choices: build custom compact components rather than importing a heavy UI kit.

**Primary recommendation:** Use Vite + React + TypeScript + Tailwind v4 + Recharts 3.x + TanStack Query v5. Build all UI components as small custom components — no Shadcn, no MUI, no Radix. The terminal density aesthetic requires full CSS control.

---

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| vite | 6.x | Build tool + dev server | 40x faster than CRA; native ES modules; hot reload |
| react | 19.x | UI framework | Current major version; full ecosystem support |
| react-dom | 19.x | React DOM renderer | Paired with react |
| typescript | 5.x | Type safety | Locked to project; IDE support for API response types |
| @vitejs/plugin-react | 4.x | Vite React plugin (SWC) | Official plugin; fast refresh; JSX support |

### Data & Charts
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| @tanstack/react-query | 5.x | Server state, caching, polling | All GET endpoint fetches; scan status polling |
| recharts | 3.x | Chart rendering | P&L line chart (DASH-04) and calibration scatter (DASH-06/CAL-03) |
| @tanstack/react-table | 8.x | Headless table with column sorting | Markets table (DASH-01) — sortable by edge column |

### Styling
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| tailwindcss | 4.x | Utility-first CSS | All layout and color; dark theme via direct class usage |
| @tailwindcss/vite | 4.x | Vite plugin for Tailwind v4 | Replaces PostCSS setup entirely in Tailwind v4 |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| TanStack Table | Custom HTML table | TanStack Table handles sorting state cleanly; less code |
| Recharts | Nivo, Victory, Chart.js | Recharts is explicitly specified in CONTEXT.md; smallest bundle for SVG charts |
| TanStack Query | useEffect + fetch | TanStack Query handles deduplication, stale-while-revalidate, polling — avoids race conditions |
| Custom components | Shadcn/ui | Shadcn defaults to light mode; trading terminal density requires too much CSS override |

**Installation:**
```bash
# In /dashboard directory (new Vite project)
npm create vite@latest . -- --template react-ts
npm install @tanstack/react-query recharts @tanstack/react-table
npm install -D tailwindcss @tailwindcss/vite
```

---

## Architecture Patterns

### Recommended Project Structure
```
dashboard/
├── src/
│   ├── api/
│   │   └── client.ts          # fetch wrappers for each endpoint
│   ├── components/
│   │   ├── StatCard.tsx        # single stat card (label + number)
│   │   ├── Badge.tsx           # confidence/status pills
│   │   ├── MarketsTable.tsx    # TanStack Table with edge sort
│   │   ├── RecommendationsPanel.tsx
│   │   ├── PortfolioPanel.tsx  # open positions table
│   │   ├── PnlChart.tsx        # Recharts LineChart
│   │   ├── CalibrationChart.tsx # Recharts ScatterChart
│   │   ├── WhalePanel.tsx
│   │   └── ScanButton.tsx      # POST /api/scan + status polling
│   ├── hooks/
│   │   └── useScan.ts          # scan trigger + polling logic
│   ├── types/
│   │   └── api.ts              # TypeScript interfaces matching Pydantic models
│   ├── App.tsx                 # single page layout
│   ├── main.tsx
│   └── index.css               # @import "tailwindcss"
├── index.html
├── vite.config.ts
├── tsconfig.json
└── package.json
```

### Pattern 1: Tailwind CSS v4 with Vite Plugin
**What:** Single import in index.css; no tailwind.config.js required; Vite plugin handles everything
**When to use:** New project with Tailwind v4
```typescript
// vite.config.ts
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
})
```

```css
/* index.css */
@import "tailwindcss";
```

### Pattern 2: Vite Dev Server Proxy
**What:** Forward `/api/*` requests from localhost:5173 to localhost:8000 to avoid CORS in dev
**When to use:** Always in dev — backend runs on a different port
**Key insight:** The FastAPI backend already has CORS configured for localhost:5173, but using the Vite proxy eliminates the need for hardcoded `http://localhost:8000` URLs in the frontend. Use relative `/api/...` paths in the frontend.

```typescript
// vite.config.ts — proxy section (see Pattern 1 above)
server: {
  proxy: {
    '/api': {
      target: 'http://localhost:8000',
      changeOrigin: true,
    },
  },
}
```

### Pattern 3: TanStack Query Setup
**What:** QueryClientProvider at root; useQuery hook per panel
**When to use:** Every API call
```typescript
// main.tsx
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
const queryClient = new QueryClient()

ReactDOM.createRoot(document.getElementById('root')!).render(
  <QueryClientProvider client={queryClient}>
    <App />
  </QueryClientProvider>
)

// In a component
import { useQuery } from '@tanstack/react-query'
const { data, isLoading, error } = useQuery({
  queryKey: ['markets'],
  queryFn: () => fetch('/api/markets').then(r => r.json()),
  refetchInterval: 60_000,  // optional auto-refresh every 60s
})
```

### Pattern 4: Recharts ResponsiveContainer + LineChart (P&L Chart)
**What:** Wrap chart in ResponsiveContainer for fluid width; apply dark-compatible colors via props
**When to use:** DASH-04 cumulative ROI over time chart
```typescript
// PnlChart.tsx
import {
  ResponsiveContainer, LineChart, Line,
  XAxis, YAxis, CartesianGrid, Tooltip
} from 'recharts'

// data: SnapshotOut[] from /api/portfolio/history
// Each item: { snapshot_at: string, roi: number }

<div className="h-48">
  <ResponsiveContainer width="100%" height="100%">
    <LineChart data={snapshots} margin={{ top: 5, right: 10, left: 0, bottom: 5 }}>
      <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
      <XAxis dataKey="snapshot_at" stroke="#94a3b8" tick={{ fontSize: 10 }} />
      <YAxis stroke="#94a3b8" tick={{ fontSize: 10 }} unit="%" />
      <Tooltip
        contentStyle={{ background: '#1e293b', border: '1px solid #334155', color: '#f8fafc' }}
      />
      <Line type="monotone" dataKey="roi" stroke="#60a5fa" dot={false} strokeWidth={2} />
    </LineChart>
  </ResponsiveContainer>
</div>
```

### Pattern 5: Recharts ScatterChart (Calibration Chart)
**What:** Plot calibration buckets with a reference diagonal line (perfect calibration = y=x)
**When to use:** DASH-06, CAL-03 — `calibration_buckets[]` from `/api/performance`
```typescript
// CalibrationChart.tsx
// CalibrationBucketOut: { label, count, avg_predicted, avg_actual, calibration_error }
import {
  ResponsiveContainer, ScatterChart, Scatter,
  XAxis, YAxis, CartesianGrid, Tooltip, ReferenceLine
} from 'recharts'

<div className="h-48">
  <ResponsiveContainer width="100%" height="100%">
    <ScatterChart margin={{ top: 5, right: 10, left: 0, bottom: 5 }}>
      <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
      <XAxis
        type="number" dataKey="avg_predicted"
        domain={[0, 1]} stroke="#94a3b8" tick={{ fontSize: 10 }}
        label={{ value: 'Predicted', position: 'insideBottom', fill: '#94a3b8', fontSize: 10 }}
      />
      <YAxis
        type="number" dataKey="avg_actual"
        domain={[0, 1]} stroke="#94a3b8" tick={{ fontSize: 10 }}
        label={{ value: 'Actual', angle: -90, position: 'insideLeft', fill: '#94a3b8', fontSize: 10 }}
      />
      <Tooltip
        contentStyle={{ background: '#1e293b', border: '1px solid #334155', color: '#f8fafc' }}
        formatter={(val: number) => (val * 100).toFixed(1) + '%'}
      />
      {/* Perfect calibration reference line */}
      <ReferenceLine segment={[{x: 0, y: 0}, {x: 1, y: 1}]} stroke="#334155" strokeDasharray="4 4" />
      <Scatter data={calibrationBuckets} fill="#60a5fa" />
    </ScatterChart>
  </ResponsiveContainer>
</div>
```

### Pattern 6: TanStack Table with Column Sorting
**What:** Headless table hook; render your own `<table>` HTML; column sort state managed by hook
**When to use:** DASH-01 markets table — sortable by edge
```typescript
// MarketsTable.tsx
import {
  useReactTable, getCoreRowModel, getSortedRowModel,
  flexRender, SortingState, ColumnDef
} from '@tanstack/react-table'
import { useState } from 'react'

const [sorting, setSorting] = useState<SortingState>([
  { id: 'edge', desc: true }  // default sort: highest edge first
])

const table = useReactTable({
  data: markets,
  columns,
  state: { sorting },
  onSortingChange: setSorting,
  getCoreRowModel: getCoreRowModel(),
  getSortedRowModel: getSortedRowModel(),
})

// Row highlight for positive edge:
// className={`${row.original.edge > 0 ? 'bg-green-950/30 border-l-2 border-green-500' : ''}`}
```

### Pattern 7: Scan Button with Status Polling
**What:** POST /api/scan returns 202 + run_id; poll GET /api/scan/{run_id}/status until complete
**When to use:** Scan trigger button in header
```typescript
// useScan.ts
const [scanning, setScanning] = useState(false)

const triggerScan = async () => {
  setScanning(true)
  const { run_id } = await fetch('/api/scan', { method: 'POST' }).then(r => r.json())

  // Poll until done
  const poll = setInterval(async () => {
    const status = await fetch(`/api/scan/${run_id}/status`).then(r => r.json())
    if (status.status === 'complete' || status.status === 'failed') {
      clearInterval(poll)
      setScanning(false)
      queryClient.invalidateQueries()  // refresh all panels
    }
  }, 2000)
}
```

### Pattern 8: TypeScript API Types
**What:** Mirror Pydantic models as TypeScript interfaces for type-safe data access
**When to use:** Define in `src/types/api.ts`, import in all components
```typescript
// types/api.ts
export interface MarketOut {
  condition_id: string
  question: string
  category: string
  volume_24h: number
  liquidity: number
  end_date: string
  yes_price: number
  no_price: number
  edge: number | null
}

export interface RecommendationOut {
  id: number
  condition_id: string
  question: string
  side: 'YES' | 'NO'
  ai_probability: number
  market_price: number
  edge: number
  confidence: 'LOW' | 'MEDIUM' | 'HIGH'
  reasoning: string
  composite_score: number
  status: 'active' | 'resolved_win' | 'resolved_loss'
  created_at: string
}

export interface PortfolioOut {
  balance: number
  unrealized_pnl: number
  realized_pnl: number
  roi: number
  win_rate: number
  open_positions: PositionOut[]
}

export interface SnapshotOut {
  id: number
  balance: number
  unrealized_pnl: number
  realized_pnl: number
  roi: number
  win_rate: number
  snapshot_at: string
}

export interface CalibrationBucketOut {
  label: string
  count: number
  avg_predicted: number
  avg_actual: number
  calibration_error: number
}

export interface PerformanceOut {
  win_rate: number
  avg_edge: number
  roi: number
  total_trades: number
  calibration_buckets: CalibrationBucketOut[]
}

export interface WhaleTradeOut {
  id: number
  condition_id: string
  question: string
  token_id: string
  side: 'YES' | 'NO'
  size_usd: number
  price: number
  detected_at: string
}
```

### Anti-Patterns to Avoid
- **Importing Shadcn/ui or MUI:** These default to light backgrounds and require extensive dark mode overrides. The terminal aesthetic is faster to achieve with raw Tailwind.
- **Setting fixed pixel widths on charts:** Always use `width="100%"` with `ResponsiveContainer` — never hardcode `width={400}`.
- **Fetching in useEffect:** Creates race conditions, no deduplication, no cache. Use TanStack Query exclusively.
- **Responsive mobile CSS:** The context explicitly states "localhost dashboard is sufficient" — don't spend time on mobile breakpoints.
- **PostCSS config with Tailwind v4:** The new Vite plugin replaces PostCSS entirely. Adding `postcss.config.js` alongside `@tailwindcss/vite` causes conflicts.
- **Tailwind v3 syntax in v4:** The `tailwind.config.js` content array is not used in v4 — content detection is automatic. Don't add it.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Table column sort | Manual array.sort() + click handlers + sort icons | TanStack Table v8 `getSortedRowModel()` | Multi-column sort, stable sort, accessible aria attributes |
| Chart rendering | SVG/Canvas by hand | Recharts 3.x | Tooltip, responsive, animation, axis formatting — 1000+ lines of complexity |
| Server state cache | useEffect + useState + loading flags | TanStack Query v5 | Deduplication, background refetch, stale-while-revalidate, error retry |
| Polling loop | setInterval in component | TanStack Query `refetchInterval` or manual poll in hook | Handles cleanup, page visibility, component unmount |
| CSS dark theme | Custom CSS variables + theme toggle | Direct Tailwind slate-* classes | No toggle needed — always dark; direct classes are simpler |

**Key insight:** This is a personal monitoring tool with <50 markets and <20 recommendations. Don't optimize for virtualization, infinite scroll, or complex state management — simplicity wins.

---

## Common Pitfalls

### Pitfall 1: ResponsiveContainer Height Must Be Set on Parent
**What goes wrong:** `height="100%"` on ResponsiveContainer requires the parent div to have an explicit height. Without it, the chart renders at 0px.
**Why it happens:** CSS `height: 100%` with no parent height to inherit from collapses to zero.
**How to avoid:** Always wrap ResponsiveContainer in a div with a fixed or known height: `<div className="h-48">`.
**Warning signs:** Chart renders but shows empty space; browser devtools shows 0px SVG height.

### Pitfall 2: Recharts Tooltip Background on Dark Theme
**What goes wrong:** Default Tooltip renders with white background on dark charts, making it look broken.
**How to avoid:** Always pass `contentStyle` to Tooltip:
```typescript
<Tooltip contentStyle={{ background: '#1e293b', border: '1px solid #334155', color: '#f8fafc' }} />
```

### Pitfall 3: TanStack Query v5 API Changes from v4
**What goes wrong:** v4 used `cacheTime`; v5 renamed it to `gcTime`. Using v4 docs with v5 code causes silent failures.
**How to avoid:** Always check v5 docs at `tanstack.com/query/v5/`. Key v5 changes: `cacheTime` → `gcTime`; `onSuccess/onError` callbacks removed from `useQuery` (use `useEffect` to watch `data`/`error` instead).

### Pitfall 4: CalibrationBuckets Empty State
**What goes wrong:** `/api/performance` returns `calibration_buckets: []` until enough resolved markets exist. The ScatterChart with empty data renders a blank chart with no helpful message.
**How to avoid:** Check `calibration_buckets.length === 0` and render an empty state message instead of the chart container.
**Warning signs:** Blank gray box where chart should be.

### Pitfall 5: Vite Proxy Not Applied on Build
**What goes wrong:** Vite's `server.proxy` only applies during `vite dev`. If someone opens the built HTML directly (not through a server), proxy doesn't exist.
**Why it happens:** This is a dev-only tool; there's no production build concern here.
**How to avoid:** No concern for this project — it's a localhost-only monitoring tool. Just document that it requires `npm run dev`.

### Pitfall 6: Tailwind v4 Custom Colors Require CSS Variable Syntax
**What goes wrong:** Tailwind v4 uses CSS-first config. Custom theme extensions that worked in `tailwind.config.js` in v3 won't work in v4 without using `@theme` in CSS.
**How to avoid:** For this project, skip custom theme extensions entirely. Use inline hex values via Tailwind's arbitrary value syntax (`bg-[#0f172a]`) or use the built-in slate/green/red palette which already matches the required colors exactly.
**Note:** `bg-slate-900` = `#0f172a`, `bg-slate-800` = `#1e293b` — no custom config needed.

### Pitfall 7: Number Formatting for P&L Values
**What goes wrong:** JavaScript's default float rendering shows `0.1 + 0.2 = 0.30000000000000004`. P&L values must be formatted consistently.
**How to avoid:** Use `toFixed(2)` for currency and `toFixed(1)` for percentages. Create a small utility:
```typescript
const fmt = {
  usd: (n: number) => (n >= 0 ? '+' : '') + '$' + Math.abs(n).toFixed(2),
  pct: (n: number) => (n >= 0 ? '+' : '') + n.toFixed(1) + '%',
  price: (n: number) => n.toFixed(3),  // monospace — 3 decimal places for Polymarket prices
}
```

---

## Code Examples

### API Client Module
```typescript
// src/api/client.ts
// Source: vite proxy config above — use relative /api paths

const BASE = '/api'

export const api = {
  markets: () => fetch(`${BASE}/markets`).then(r => r.json()),
  recommendations: () => fetch(`${BASE}/recommendations`).then(r => r.json()),
  portfolio: () => fetch(`${BASE}/portfolio`).then(r => r.json()),
  portfolioHistory: () => fetch(`${BASE}/portfolio/history`).then(r => r.json()),
  performance: () => fetch(`${BASE}/performance`).then(r => r.json()),
  whales: () => fetch(`${BASE}/whales`).then(r => r.json()),
  scan: () => fetch(`${BASE}/scan`, { method: 'POST' }).then(r => r.json()),
  scanStatus: (runId: string) => fetch(`${BASE}/scan/${runId}/status`).then(r => r.json()),
}
```

### Badge Component
```typescript
// src/components/Badge.tsx
type BadgeVariant = 'green' | 'yellow' | 'gray' | 'blue' | 'red'

const variantClasses: Record<BadgeVariant, string> = {
  green:  'bg-green-500/20 text-green-400 border border-green-500/30',
  yellow: 'bg-yellow-500/20 text-yellow-400 border border-yellow-500/30',
  gray:   'bg-slate-600/40 text-slate-400 border border-slate-600',
  blue:   'bg-blue-500/20 text-blue-400 border border-blue-500/30',
  red:    'bg-red-500/20 text-red-400 border border-red-500/30',
}

export function Badge({ label, variant }: { label: string; variant: BadgeVariant }) {
  return (
    <span className={`inline-flex items-center px-1.5 py-0.5 rounded text-xs font-medium ${variantClasses[variant]}`}>
      {label}
    </span>
  )
}

// Confidence badge helper
export function ConfidenceBadge({ level }: { level: 'LOW' | 'MEDIUM' | 'HIGH' }) {
  const map = { HIGH: 'green', MEDIUM: 'yellow', LOW: 'gray' } as const
  return <Badge label={level} variant={map[level]} />
}

// Recommendation status badge helper
export function StatusBadge({ status }: { status: string }) {
  if (status === 'active') return <Badge label="ACTIVE" variant="blue" />
  if (status === 'resolved_win') return <Badge label="WIN" variant="green" />
  return <Badge label="LOSS" variant="red" />
}
```

### StatCard Component
```typescript
// src/components/StatCard.tsx
interface StatCardProps {
  label: string
  value: string
  valueColor?: 'green' | 'red' | 'neutral'
}

export function StatCard({ label, value, valueColor = 'neutral' }: StatCardProps) {
  const colorClass = {
    green: 'text-green-400',
    red: 'text-red-400',
    neutral: 'text-slate-50',
  }[valueColor]

  return (
    <div className="bg-slate-800 border border-slate-700 rounded p-3">
      <div className="text-xs text-slate-400 uppercase tracking-wide mb-1">{label}</div>
      <div className={`text-xl font-bold font-mono ${colorClass}`}>{value}</div>
    </div>
  )
}
```

### App.tsx Layout Skeleton
```typescript
// src/App.tsx
export default function App() {
  return (
    <div className="min-h-screen bg-slate-900 text-slate-50">
      <div className="max-w-screen-2xl mx-auto p-4 space-y-4">
        {/* Row 1: Header */}
        <header className="flex items-center justify-between border-b border-slate-700 pb-3">
          <h1 className="text-lg font-bold text-blue-400 font-mono tracking-widest">
            POLYMARKET SCOUT
          </h1>
          <ScanButton />
        </header>

        {/* Row 2: Stat Cards */}
        <div className="grid grid-cols-5 gap-3">
          {/* StatCard x5 */}
        </div>

        {/* Row 3: Charts */}
        <div className="grid grid-cols-2 gap-3">
          <div className="bg-slate-800 border border-slate-700 rounded p-3">
            <h2 className="text-xs text-slate-400 uppercase tracking-wide mb-2">P&L Over Time</h2>
            <PnlChart />
          </div>
          <div className="bg-slate-800 border border-slate-700 rounded p-3">
            <h2 className="text-xs text-slate-400 uppercase tracking-wide mb-2">AI Calibration</h2>
            <CalibrationChart />
          </div>
        </div>

        {/* Row 4: Recommendations */}
        <RecommendationsPanel />

        {/* Row 5: Markets Table */}
        <MarketsTable />

        {/* Row 6: Whale + Open Positions */}
        <div className="grid grid-cols-2 gap-3">
          <WhalePanel />
          <PortfolioPanel />
        </div>
      </div>
    </div>
  )
}
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Create React App | Vite | 2022 | 40x faster dev server; CRA deprecated |
| Tailwind PostCSS setup | @tailwindcss/vite plugin | Tailwind v4, Jan 2025 | No tailwind.config.js or PostCSS config needed |
| React Query v4 | TanStack Query v5 | Oct 2023 | `cacheTime` → `gcTime`; callbacks removed from `useQuery` |
| Recharts 2.x | Recharts 3.x | 2024 | Better TypeScript types; active maintenance (3.8.1 as of March 2026) |
| useEffect data fetching | TanStack Query | 2021+ | Cache, deduplication, background refetch |

**Deprecated/outdated:**
- `react-scripts` (CRA): Deprecated; do not use
- `tailwind.config.js` content array: Not needed in Tailwind v4; automatic content detection
- React Query v4's `onSuccess`/`onError` in `useQuery`: Removed in v5; use `useEffect` to watch `data`/`error` state
- `@tailwind base/components/utilities` directives: Replaced by `@import "tailwindcss"` in Tailwind v4

---

## Open Questions

1. **Whales endpoint URL**
   - What we know: Context mentions `GET /api/whales` but REQUIREMENTS shows `WhaleTradeOut` model without confirming endpoint path
   - What's unclear: Is it `/api/whales` or `/api/whale-activity`? STATE.md doesn't document the whales endpoint explicitly
   - Recommendation: Check `scout/api/routes.py` at implementation time. The model shape is confirmed; the URL needs verification against Phase 6 output.

2. **Calibration chart empty state threshold**
   - What we know: `calibration_buckets` is empty until resolved markets accumulate
   - What's unclear: How many buckets will be present early in paper trading (likely 0-3)
   - Recommendation: Show "Insufficient data — calibration improves as markets resolve" message when `count < 5` total samples across all buckets. Render chart only when data is meaningful.

3. **Portfolio history pagination**
   - What we know: STATE.md flags "pagination strategy for `/api/portfolio/history` cumulative P&L chart needs index design"
   - What's unclear: Whether Phase 6 implemented pagination or returns all snapshots
   - Recommendation: Query all history on load; if performance is slow, add `?limit=200` parameter. The chart only benefits from ~30-50 recent points anyway.

---

## Sources

### Primary (HIGH confidence)
- Vite official docs (vite.dev/config/server-options) — proxy configuration verified
- Recharts npm (npmjs.com/package/recharts) — confirmed v3.8.1 current as of March 2026
- TanStack Query v5 docs (tanstack.com/query/v5/) — useQuery API, refetchInterval, v5 breaking changes
- TanStack Table v8 docs (tanstack.com/table/v8/) — sorting guide, getSortedRowModel

### Secondary (MEDIUM confidence)
- Tailwind CSS v4 announcement (tailwindcss.com/blog/tailwindcss-v4) — CSS-first config, @tailwindcss/vite plugin, no PostCSS needed
- Recharts API docs (recharts.github.io/en-US/api/) — LineChart, ScatterChart, ResponsiveContainer props
- TanStack Query real-time polling guide (samwithcode.in/tutorial/react-js/real-time-polling) — refetchInterval pattern

### Tertiary (LOW confidence — implementation-level details to verify)
- Various Medium posts on Vite + Tailwind v4 setup patterns
- Community examples for Recharts dark theme customization

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — Vite, React, Recharts, TanStack Query are current ecosystem standards with verified current versions
- Architecture: HIGH — Patterns derived from official docs and established conventions; TypeScript types derived directly from CONTEXT.md Pydantic models
- Pitfalls: MEDIUM — ResponsiveContainer height and Tailwind v4 config pitfalls verified; Recharts tooltip dark mode from community patterns (not official docs)

**Research date:** 2026-03-29
**Valid until:** 2026-04-29 (stable ecosystem; Tailwind v4 released Jan 2025, TanStack Query v5 Oct 2023 — no major churn expected)
