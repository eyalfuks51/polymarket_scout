# Token Usage Tracking — Design Spec

**Date:** 2026-04-06
**Status:** Approved
**Scope:** DB persistence + API endpoint + Dashboard panel

---

## Context

Token consumption from Claude API calls is currently logged to stdout and displayed in CLI output but never persisted. The user is on a Claude MAX plan (not billed per token — tokens count against a daily/weekly usage budget). Goal: persist per-agent token usage per run and surface it in the dashboard as a dedicated panel.

---

## 1. Database

### New Table: `token_usage_logs`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | Integer | PK, autoincrement | |
| `run_id` | String | NOT NULL | UUID shared across all agents in one run |
| `pipeline` | String | NOT NULL | `"v1"` or `"v2"` |
| `agent` | String | NOT NULL | `"bear"`, `"bull"`, `"calibrator"` (v2) or `"tier1"`, `"tier2"` (v1) |
| `input_tokens` | Integer | NOT NULL | |
| `output_tokens` | Integer | NOT NULL | |
| `markets_analyzed` | Integer | NOT NULL, default 0 | Markets processed in this run |
| `logged_at` | DateTime | NOT NULL | UTC timestamp of run completion |

**SQLAlchemy model:** `TokenUsageLogRow` in `scout/db/models.py`

**One row per agent per run.** A v2 scan produces 3 rows (bear, bull, calibrator) sharing the same `run_id`. A v1 daily run produces 2 rows (tier1, tier2).

No `cost_usd` column — user is on MAX plan; tokens are the meaningful metric.

---

## 2. Backend

### Persistence Helper

New function `log_token_usage(session, run_id, pipeline, agents, markets_analyzed)` in `scout/db/queries.py`:

- `agents`: list of `(agent_name: str, input_tokens: int, output_tokens: int)` tuples
- Bulk-inserts all rows in one transaction
- `logged_at` = `datetime.utcnow()`

### Hooking Into Pipelines

**v2 pipeline** — after `run_debate()` returns `DebateResult` in `scout/pipeline.py`:
```
log_token_usage(session, run_id, "v2", [
    ("bear", debate.bear_usage.input_tokens, debate.bear_usage.output_tokens),
    ("bull", debate.bull_usage.input_tokens, debate.bull_usage.output_tokens),
    ("calibrator", debate.calibrator_usage.input_tokens, debate.calibrator_usage.output_tokens),
], markets_analyzed=market_count)
```

**v1 pipeline** — after `run_analysis()` returns in `scout/cli/daily.py`:
```
summary = usage_summary  # already returned from run_analysis()
log_token_usage(session, run_id, "v1", [
    ("tier1", summary["tier1"]["input_tokens"], summary["tier1"]["output_tokens"]),
    ("tier2", summary["tier2"]["input_tokens"], summary["tier2"]["output_tokens"]),
], markets_analyzed=len(all_analyzed))
```

Both pipelines generate a `run_id = str(uuid.uuid4())` at run start.

### New API Endpoint

**`GET /token-usage`**

Query params:
- `days: int = 7` (default 7, max 90)

Response shape:
```json
{
  "runs": [
    {
      "run_id": "abc-123",
      "pipeline": "v2",
      "markets_analyzed": 5,
      "logged_at": "2026-04-06T12:00:00Z",
      "agents": [
        {"agent": "bear", "input_tokens": 4200, "output_tokens": 1800},
        {"agent": "bull", "input_tokens": 4100, "output_tokens": 1750},
        {"agent": "calibrator", "input_tokens": 3900, "output_tokens": 1200}
      ],
      "total_input": 12200,
      "total_output": 4750
    }
  ],
  "daily_totals": [
    {"date": "2026-04-06", "input_tokens": 52000, "output_tokens": 21000, "runs": 4}
  ],
  "agent_breakdown": [
    {"agent": "bear", "input_tokens": 18000, "output_tokens": 7200},
    {"agent": "bull", "input_tokens": 17500, "output_tokens": 7000},
    {"agent": "calibrator", "input_tokens": 16500, "output_tokens": 6800}
  ]
}
```

Aggregation is done server-side. Pydantic response models added to `scout/api/routes.py`.

---

## 3. Dashboard UI

### New Component: `TokenUsagePanel`

**File:** `dashboard/src/components/TokenUsagePanel.tsx`

**Placement:** After `WhalePanel` in `App.tsx`

**Layout (top to bottom):**

1. **Header row** — "Token Usage" title + period selector (7d / 14d / 30d pill buttons, default 7d)

2. **Summary stat cards** (inline row, 3 mini-cards):
   - "Total Tokens" — sum of input+output for selected period
   - "Runs" — total run count
   - "Avg per Run" — total tokens / runs (rounded)

3. **Daily consumption bar chart** — Stacked bars, one per day:
   - Input tokens = one color (e.g. blue-400)
   - Output tokens = stacked on top (e.g. green-400)
   - X-axis: dates, Y-axis: token count with K/M formatting
   - Uses Recharts (`BarChart`, `Bar`, `XAxis`, `YAxis`, `Tooltip`, `Legend`)

4. **Agent breakdown table** — Simple table rows showing each agent's total input+output tokens for the period, with a thin progress bar showing share of total. Agents sorted by total tokens desc.

**Behavior:**
- React Query fetch: `GET /token-usage?days={period}`, `staleTime: 60_000`, refetch every 60s
- Period selector updates `days` param, triggers re-fetch
- Empty state: "No usage data yet — run a scan to start tracking"
- Styling: matches existing panel pattern (dark card, same border/radius as WhalePanel)

**Recharts:** Already available in dashboard dependencies (used by PnlChart / CalibrationChart). No new packages needed.

---

## Out of Scope

- Cost tracking in USD (not relevant on MAX plan)
- Per-market granularity (per-run breakdown is sufficient)
- Historical trend alerts or budget warnings
- Export/download functionality
