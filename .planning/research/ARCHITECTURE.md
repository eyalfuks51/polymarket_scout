# Architecture Research

**Domain:** Prediction market analysis — v1.1 feature integration
**Researched:** 2026-03-30
**Confidence:** HIGH (based on direct reading of existing source, no speculation)

---

## Context: This Is an Integration Document

The v1.0 architecture is already established and running. This document answers one question: **how do the v1.1 features wire into the existing 4-stage pipeline without breaking it?**

The five features requiring architectural decisions are:

1. **A1 — Parallel Claude CLI execution** (asyncio.gather + semaphore in `pipeline.py`)
2. **A2 — Token usage tracking** (parse `usage` from `claude_runner.py`, surface in `telegram.py`)
3. **C1 — Brier score tracking per category** (extend `calibration.py`, new dashboard chart)
4. **C2 — Nightly auto-tune agent** (new Claude Code subprocess, new CLI commands in `bridge.py`)
5. **C3 — Position re-evaluation agent** (new Claude Code subprocess, new CLI commands in `bridge.py`)

---

## System Overview (v1.1 State)

```
Windows Task Scheduler
├── 08:00, 14:00, 21:00 ── scout run-daily
│                               │
│              ┌────────────────┼─────────────────────────┐
│              │                │                         │
│         Stage 1          Stage 2                   Stage 3
│         Scan             Analyze + Trade            Portfolio Update
│         (gamma API       (pipeline.py)              (portfolio.py
│          → DB)           [A1: parallel]              + calibration.py)
│                                                     [C1: Brier score]
│              └────────────────┼──────────────────────────┘
│                               │
│                          Stage 4: Notify
│                          (telegram.py)
│                          [A2: token usage in digest]
│
├── 12:00 ──── claude -p < prompts/reeval-task.md
│                    │
│              scout export-positions  [new bridge.py command]
│              → Claude reads + web search
│              scout import-reeval     [new bridge.py command]
│              → DB update + Telegram alert
│              [C3: position re-eval agent]
│
└── 02:00 ──── claude -p < prompts/auto-tune-task.md
                     │
               scout export-calibration  [new bridge.py command]
               → Claude reads calibration data
               → writes data/correction_factors.json
               → rewrites prompts/tier1_scan.md
               → saves prompts/versions/<timestamp>.md
               → git commit
               [C2: nightly auto-tune agent]
```

---

## Integration Points Per Feature

### A1: Parallel Analysis (`pipeline.py`)

**Current behavior:** `AnalysisPipeline.run()` iterates `candidates` sequentially with a `for` loop — each `await self._claude_runner.run_tier1(candidate)` blocks until the previous call returns.

**Change required:** Replace the sequential loop with `asyncio.gather()` gated by a semaphore.

**Integration point:** `scout/analysis/pipeline.py` — `AnalysisPipeline.run()` Step 1 (Tier 1 loop).

**Pattern:**
```python
sem = asyncio.Semaphore(int(os.environ.get("SCOUT_MAX_PARALLEL", "3")))

async def analyze_one(candidate: dict) -> dict | None:
    async with sem:
        return await self._claude_runner.run_tier1(candidate)

results = await asyncio.gather(*[analyze_one(c) for c in candidates])
```

**Important constraint:** Tier 2 (Opus) loop stays sequential. The Tier 2 guard (`_max_tier2_per_run`) depends on processing candidates in priority order. Parallelizing Tier 2 would require buffering all results first and sorting by edge before Opus calls — defer to v1.2 if needed.

**No schema changes. No new files. One function rewritten.**

---

### A2: Token Usage Tracking (`claude_runner.py`, `telegram.py`)

**Current behavior:** `ClaudeRunner.invoke()` parses `data["result"]` from the CLI JSON output and discards the rest. The `usage` and `total_cost_usd` fields already exist in the CLI JSON envelope but are never read.

**Change required:**
1. In `ClaudeRunner.invoke()`: extract `data.get("usage", {})` and `data.get("total_cost_usd", 0.0)` before the method returns. Return them alongside or accumulate them on the runner instance.
2. In `AnalysisPipeline.run()`: accumulate token counts from all Tier 1 and Tier 2 calls. Return as part of a run summary.
3. In `run_daily_async()` (`daily.py`): add token summary to `stats` dict.
4. In `TelegramNotifier.format_daily_digest()` (`telegram.py`): add token section to digest message.

**Integration point:** `ClaudeRunner.invoke()` return type needs extending — either add optional fields to `ClaudeAnalysis` (not clean, mixes concerns) or return a `(ClaudeAnalysis | None, TokenUsage)` tuple from `invoke()`.

**Recommended approach:** Add a `TokenUsage` dataclass in `claude_runner.py` and return a tuple from `invoke()`. `run_tier1` / `run_tier2` accumulate into `self._token_totals` on the runner instance. `AnalysisPipeline` reads `runner.get_token_summary()` after `run()` completes and includes it in the return value or passes it to the stats dict.

**No schema changes. No new files. Two methods modified, one dataclass added.**

---

### C1: Brier Score Per Category (`calibration.py`, `models.py`, `CalibrationChart.tsx`)

**Current behavior:** `CalibrationTracker.compute_buckets()` groups resolved predictions by probability bucket (0-10, 10-20, etc.). There is no category breakdown. `CalibrationLogRow` has `condition_id` but no `category` column.

**Change required:**

**DB schema change:** Add `category` column to `calibration_logs` table (nullable String). Populated at trade-execution time in `PaperTradeExecutor.execute_trade()` — it already has `condition_id`, and `MarketRow` carries `category`. A simple join at insert time populates it.

**New computation method:** Add `compute_brier_by_category()` to `CalibrationTracker`. Formula: `Brier = (1/N) * Σ(forecast_prob/100 - actual_outcome)²` grouped by category.

**API exposure:** The existing `/api/calibration` endpoint (or a new `/api/brier` endpoint in `routes.py`) returns the category breakdown.

**Dashboard:** `CalibrationChart.tsx` currently renders probability bucket data. Add a second chart (or tabbed view) for Brier score per category over time. This requires a time-series query — add `period_start` to the Brier response, or query by week.

**Integration point summary:**
- `scout/db/models.py`: add `category` to `CalibrationLogRow`
- `scout/trading/executor.py`: pass `category` when creating `CalibrationLogRow`
- `scout/trading/calibration.py`: add `compute_brier_by_category()` method
- `scout/api/routes.py`: new or extended calibration endpoint
- `dashboard/src/components/CalibrationChart.tsx`: add Brier category chart

**One schema migration needed** (ALTER TABLE or recreate via `create_all` with drop — since it's SQLite on a personal tool, dropping and recreating is acceptable with a migration note).

---

### C2: Nightly Auto-Tune Agent (new files + new `bridge.py` commands)

**Current behavior:** No self-improvement mechanism exists. `prompts/tier1_scan.md` is static.

**This agent runs as a separate Claude Code process** — it is NOT part of `run_daily_async()`. It is a standalone Windows Task Scheduler job invoking a shell command.

**Architecture:**

```
Windows Task Scheduler (02:00)
    │
    └── claude -p --model opus --dangerously-skip-permissions < prompts/auto-tune-task.md
                │
                ├── scout export-calibration          [new bridge.py command]
                │       reads calibration_logs (resolved only)
                │       outputs JSON: [{condition_id, ai_probability,
                │                       actual_outcome, category, ...}]
                │
                ├── Claude analyzes bias patterns per category
                │
                ├── writes data/correction_factors.json
                │
                ├── rewrites prompts/tier1_scan.md
                │
                └── saves prompts/versions/<YYYYMMDD_HHMMSS>.md
                    git commit "auto-tune: ..."
```

**New CLI command** (`bridge.py`):
```python
@cli.command("export-calibration")
def export_calibration() -> None:
    """Export resolved calibration data as JSON to stdout."""
    # Query calibration_logs WHERE actual_outcome IS NOT NULL
    # JOIN markets for category
    # Output JSON array
```

**New files:**
- `prompts/auto-tune-task.md` — task prompt given to Claude Code. References `scout export-calibration`, instructs Claude on bias analysis and prompt rewriting.
- `data/correction_factors.json` — written by the agent, read by `tier1_scan.md` via a note section or a future injected variable.
- `prompts/versions/` — directory, auto-created by the agent.

**Key architectural constraint:** The auto-tune agent runs `scout export-calibration` as a subprocess. This means the `bridge.py` CLI must be callable standalone (it already is — it uses `get_session()` which initializes from `.env`). No changes needed to the main pipeline for this command to work.

**Integration with Tier 1 prompts:** The rewritten `tier1_scan.md` is read by `ClaudeRunner.render_prompt()` on every `run_tier1()` call. Because `render_prompt()` reads the file fresh each time via `template_path.read_text()`, prompt updates take effect immediately on the next scan run. No code changes needed for the updated prompt to propagate — the file path is already dynamic.

---

### C3: Position Re-Evaluation Agent (new files + new `bridge.py` commands)

**Current behavior:** Open positions are never revisited after the initial recommendation. There is no mechanism to detect news that changes the outlook.

**This agent also runs as a separate Claude Code process**, not inside `run_daily_async()`.

**Architecture:**

```
Windows Task Scheduler (12:00)
    │
    └── claude -p --model opus --dangerously-skip-permissions < prompts/reeval-task.md
                │
                ├── scout export-positions             [new bridge.py command]
                │       reads positions WHERE status='open'
                │       JOINs markets for question, category, end_date
                │       JOINs recommendations for ai_probability, reasoning
                │       outputs JSON array
                │
                ├── For each position: Claude does web search, re-estimates probability
                │
                └── scout import-reeval                [new bridge.py command]
                        reads JSON from stdin
                        updates calibration_logs (new reeval_probability field?)
                        triggers Telegram alert if |delta| > 10%
```

**New CLI commands** (`bridge.py`):

```python
@cli.command("export-positions")
def export_positions() -> None:
    """Export open positions with market context as JSON to stdout."""

@cli.command("import-reeval")
@click.argument("file", type=click.File("r"), default="-")
def import_reeval(file) -> None:
    """Import re-evaluation results and send Telegram alerts if delta > threshold."""
```

**DB impact:** `import-reeval` needs somewhere to write re-evaluation results. Two options:
- Option A: Write to a new `position_reevals` table (condition_id, original_probability, new_probability, reasoning, reeval_at). Clean, queryable from dashboard.
- Option B: Update `PositionRow` with `reeval_probability` and `last_reeval_at` columns. Simpler, avoids a new table.

**Recommended: Option A** (new table). Reasons: keeps position lifecycle clean, allows multiple re-evals per position over time, dashboard can show re-eval history.

**Telegram alert logic:** `import-reeval` computes `|new_probability - original_ai_probability| > 10`. If true, calls `TelegramNotifier.send_position_alert()` (new method) — or reuses the existing `_send_message()` with a formatted string. The new method is preferable for testability.

**New files:**
- `prompts/reeval-task.md` — task prompt for Claude Code
- `scout/db/models.py` — new `PositionReevalRow` table (Option A)

---

## Modified vs New Files Summary

| File | Change Type | Change |
|------|-------------|--------|
| `scout/analysis/pipeline.py` | Modified | Replace Tier 1 `for` loop with `asyncio.gather` + semaphore (A1) |
| `scout/analysis/claude_runner.py` | Modified | Extract `usage` + `total_cost_usd` from CLI JSON; add `TokenUsage` dataclass; accumulate on runner instance (A2) |
| `scout/trading/calibration.py` | Modified | Add `compute_brier_by_category()` method (C1) |
| `scout/trading/executor.py` | Modified | Pass `category` when creating `CalibrationLogRow` (C1) |
| `scout/db/models.py` | Modified | Add `category` to `CalibrationLogRow`; add `PositionReevalRow` table (C1, C3) |
| `scout/notifications/telegram.py` | Modified | Add token usage section to `format_daily_digest()`; add `send_position_alert()` method (A2, C3) |
| `scout/cli/bridge.py` | Modified | Add `export-calibration`, `export-positions`, `import-reeval` Click commands (C2, C3) |
| `scout/api/routes.py` | Modified | Extend or add calibration endpoint for Brier-by-category (C1) |
| `dashboard/src/components/CalibrationChart.tsx` | Modified | Add Brier score per category chart (C1) |
| `scout/cli/daily.py` | Modified | Thread token summary from pipeline through `stats` dict (A2) |
| `prompts/tier1_scan.md` | Modified | Add prompt de-anchoring rules (B1 — simple text edit, no code) |
| `prompts/auto-tune-task.md` | New | Task prompt for nightly Claude Code agent (C2) |
| `prompts/reeval-task.md` | New | Task prompt for daily re-eval Claude Code agent (C3) |
| `data/correction_factors.json` | New (generated) | Written by auto-tune agent; gitignored except for seeded empty version (C2) |
| `prompts/versions/` | New (directory) | Prompt version history; gitignored or selectively committed (C2) |

---

## Data Flow Changes

### A1: Parallel Tier 1

```
Before:
candidates → [for loop] → run_tier1(c1) → run_tier1(c2) → run_tier1(c3) → ...
                           (60 min sequential)

After:
candidates → asyncio.gather([run_tier1(c) for c in candidates], semaphore=3)
             → ~20 min (3 concurrent Claude CLI subprocesses)

Tier 2 unchanged: still sequential, gated by _max_tier2_per_run counter
```

### A2: Token Tracking

```
invoke() → parses CLI JSON → extracts usage dict → stores on ClaudeRunner._token_totals
                                                         │
pipeline.run() completes → reads runner.get_token_summary()
                                    │
run_daily_async() → stats["token_usage"] = summary
                                    │
TelegramNotifier.format_daily_digest() → renders token section
                                    │
Telegram daily digest includes usage line
```

### C1: Brier Score

```
PaperTradeExecutor.execute_trade()
    → creates CalibrationLogRow(category=market.category, ...)  ← NEW field

CalibrationTracker.compute_brier_by_category()
    → reads resolved CalibrationLogRow WHERE actual_outcome IS NOT NULL
    → groups by category
    → computes Brier per group
    → returns {category: {brier_score, n, bias}}

FastAPI /api/calibration (or /api/brier)
    → returns category breakdown
    → React CalibrationChart renders per-category bars
```

### C2: Auto-Tune Agent

```
[nightly, separate process]
scout export-calibration
    → SELECT cl.*, m.category FROM calibration_logs cl
      JOIN markets m ON cl.condition_id = m.condition_id
      WHERE cl.actual_outcome IS NOT NULL
    → stdout JSON

Claude Code reads JSON via auto-tune-task.md
    → analyzes bias patterns
    → writes data/correction_factors.json
    → rewrites prompts/tier1_scan.md
    → git commit

[Next scan run]
ClaudeRunner.render_prompt() reads updated tier1_scan.md
    → new bias correction instructions injected automatically
```

### C3: Position Re-Eval Agent

```
[daily noon, separate process]
scout export-positions
    → SELECT p.*, m.question, m.category, r.ai_probability, r.reasoning
      FROM positions p
      JOIN markets m ON p.condition_id = m.condition_id
      JOIN recommendations r ON p.condition_id = r.condition_id
      WHERE p.status = 'open'
    → stdout JSON

Claude Code reads JSON via reeval-task.md
    → for each position: web search → new probability estimate
    → outputs JSON: [{condition_id, new_probability, reasoning, delta}]

scout import-reeval < reeval_results.json
    → INSERT INTO position_reevals(...)
    → for each result: if |delta| > 0.10:
        TelegramNotifier.send_position_alert(...)
```

---

## Architectural Patterns Preserved

### Pattern: pipeline.py is the single orchestrator
All v1.1 pipeline changes (A1, A2) modify only `pipeline.py` and `claude_runner.py`. Nothing in `daily.py`, `bridge.py`, or the trading layer is changed by parallelism. The `run_analysis()` entry point signature stays the same.

### Pattern: bridge.py as the DB/CLI boundary
New agent commands (`export-calibration`, `export-positions`, `import-reeval`) follow the existing bridge.py pattern exactly: Click command → module-level helper function → `get_session()` → SQL query → `click.echo(json.dumps(...))`. The helper functions are importable by tests without Click context.

### Pattern: agents are external processes, not pipeline stages
The auto-tune (C2) and re-eval (C3) agents are NOT stages 5 and 6 of `run_daily_async()`. They run as separate Task Scheduler jobs invoking Claude CLI directly. This keeps `run_daily_async()` clean and means agent failures never corrupt the main pipeline.

### Pattern: ClaudeRunner reads prompt files fresh on every call
`render_prompt()` calls `template_path.read_text()` every invocation. The auto-tune agent can rewrite `tier1_scan.md` at 02:00, and the next 08:00 scan picks it up without any process restart or config reload.

---

## Anti-Patterns to Avoid

### Anti-Pattern 1: Parallelizing Tier 2

**What:** Applying `asyncio.gather` to the Tier 2 (Opus) loop the same as Tier 1.

**Why it's wrong:** Tier 2 runs on the top candidates after ranking by edge. If you parallelize Tier 2, you must first collect all Tier 1 results (correct), then run all Tier 2 calls concurrently. But the `_max_tier2_per_run` guard selects the best N by edge — this requires sorting before dispatch. Parallelizing Tier 2 for only 5 calls (the current max) gives minimal speedup and adds complexity. Tier 1 is the bottleneck with ~50 candidates; Tier 2 is 5 calls max.

**Do this instead:** Parallelize only Tier 1. Tier 2 stays sequential with the existing count guard.

### Anti-Pattern 2: Running Agents Inside run_daily_async()

**What:** Adding the auto-tune and re-eval agents as Stage 5 and Stage 6 in `run_daily_async()`.

**Why it's wrong:** These are multi-minute Claude Code processes. Embedding them in the daily pipeline would make a 20-minute scan into a 60+ minute blocking task. They also run on different schedules (noon, 02:00) that don't align with scan times.

**Do this instead:** Keep them as standalone Task Scheduler entries invoking `claude -p < prompts/task.md`. They communicate with the main system only through the DB (via bridge.py commands) and the file system (prompt files).

### Anti-Pattern 3: Storing Token Counts Per-Market in DB

**What:** Adding a `token_count` column to `CalibrationLogRow` or `RecommendationRow` to track per-market usage.

**Why it's wrong:** Token tracking is a run-level concern, not a per-market concern. Storing it per-market adds DB complexity for data that's only useful in aggregate. The Claude CLI JSON already provides per-call usage counts.

**Do this instead:** Accumulate on the `ClaudeRunner` instance during `run()`. Report as a run summary in `stats` dict. No DB column needed.

### Anti-Pattern 4: Writing the Agent Output Directly to prompts/tier1_scan.md Without Versioning

**What:** Having the auto-tune agent overwrite `tier1_scan.md` in-place with no history.

**Why it's wrong:** If the agent produces a bad prompt (e.g., overcorrects bias on a thin dataset), there is no way to roll back without git. The agent runs at 02:00 while the next scan runs at 08:00 — a bad prompt could silently degrade several runs before detection.

**Do this instead:** Auto-tune agent saves `prompts/versions/<timestamp>.md` before overwriting. The git commit the agent makes provides rollback. If the agent detects insufficient data (< 20 resolved markets per category), it skips rewriting and logs a warning instead.

---

## Build Order for v1.1 Features

Dependencies are not equal — some features are pure file edits, others require schema migrations.

```
Phase 1 (No schema changes, immediate value):
  A3: Duplicate position check    → executor.py (1 query before open)
  A4: Zero-size trade guard       → executor.py + sizing.py (1 condition)
  B1: Prompt de-anchoring         → prompts/tier1_scan.md (text edit only)

  These are safe because they only add guards, never change flow.

Phase 2 (In-pipeline changes):
  A1: Parallel Tier 1             → pipeline.py (refactor existing loop)
  A2: Token tracking              → claude_runner.py + telegram.py + daily.py

  A1 and A2 are independent — can be done in either order.
  A1 changes pipeline.run(); A2 changes invoke() return + stats dict.

Phase 3 (Schema migration required):
  C1: Brier score per category    → models.py + calibration.py + executor.py
                                     + routes.py + CalibrationChart.tsx
  B2: Short-term market priority  → market_scanner.py + composite.py

  C1 requires adding `category` to calibration_logs — do this BEFORE
  any new trades are executed so data is complete from the start.

Phase 4 (New agents — most complex, depend on C1 data):
  C2: Auto-tune agent             → bridge.py + prompts/ + task scheduler
  C3: Position re-eval agent      → bridge.py + models.py + telegram.py
                                     + prompts/ + task scheduler

  C2 needs calibration data (C1) to be meaningful.
  C3 is independent of C1 but benefits from being deployed after
  the system has several open positions to re-evaluate.

Phase 5 (Debug and polish):
  B3: Whale tracker debug         → whale.py (investigate, no arch change)
  Dashboard Brier chart           → CalibrationChart.tsx (depends on Phase 3 API)
```

---

## Integration Points Reference Table

| Feature | Files Modified | Files Created | DB Change | New CLI Commands |
|---------|---------------|---------------|-----------|-----------------|
| A1 Parallel | `pipeline.py` | — | None | — |
| A2 Token tracking | `claude_runner.py`, `telegram.py`, `daily.py` | — | None | — |
| A3 Dupe prevention | `executor.py` | — | None | — |
| A4 Zero-size fix | `executor.py`, `sizing.py` | — | None | — |
| B1 De-anchoring | `prompts/tier1_scan.md` | — | None | — |
| B2 Short-term priority | `clients/gamma.py`, `analysis/composite.py` | — | None | — |
| B3 Whale debug | `analysis/whale.py` | — | None | — |
| C1 Brier score | `calibration.py`, `executor.py`, `models.py`, `routes.py`, `CalibrationChart.tsx` | — | ADD column `calibration_logs.category` | — |
| C2 Auto-tune | `bridge.py` | `prompts/auto-tune-task.md`, `data/correction_factors.json`, `prompts/versions/` | None | `export-calibration` |
| C3 Re-eval agent | `bridge.py`, `models.py`, `telegram.py` | `prompts/reeval-task.md` | ADD table `position_reevals` | `export-positions`, `import-reeval` |

---

## Sources

- Direct source reading: `scout/analysis/pipeline.py`, `claude_runner.py`, `cli/bridge.py`, `trading/calibration.py`, `trading/executor.py`, `db/models.py`, `cli/daily.py`, `notifications/telegram.py`
- `.planning/BRIEF-v1.1.md` — feature specifications
- `.planning/PROJECT.md` — architecture decisions log

---
*Architecture research for: Polymarket Scout v1.1 — self-improving intelligence & production hardening*
*Researched: 2026-03-30*
