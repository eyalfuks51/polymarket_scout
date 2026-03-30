# Stack Research

**Domain:** Prediction market analysis + paper trading system (Python backend, React frontend)
**Researched:** 2026-03-30 (v1.1 additions — do not replace, appended below v1.0 section)
**Confidence:** HIGH (all new versions verified against PyPI/official docs as of research date)

---

## v1.0 Stack (Validated — Do Not Re-Research)

Already in production. See original research from 2026-03-28 above this section.

**Core runtime:** Python 3.12, FastAPI 0.135.x, SQLAlchemy 2.0.x + SQLite WAL, APScheduler 3.x
**AI:** Claude CLI via subprocess (Anthropic SDK not used directly — `claude -p` invocations)
**Frontend:** React 19 + Vite 8 + Tailwind v4 + Recharts 3.x
**Notifications:** python-telegram-bot 22.x
**HTTP:** httpx >=0.27,<0.29

---

## v1.1 Stack Additions

What's NEW for self-improving intelligence features. Everything below integrates with the existing stack above.

### New Python Dependencies

| Library | Version | Purpose | Why This One |
|---------|---------|---------|--------------|
| scikit-learn | >=1.6,<2.0 | `brier_score_loss()` for Brier score computation per category | Standard implementation, zero extra dependencies beyond numpy/scipy which are already pulled in transitively. One function call: `brier_score_loss(y_true, y_proba)`. No external service needed. Current stable is 1.8.0. |
| GitPython | >=3.1.40,<4.0 | Auto-commit prompt versions from nightly auto-tune agent | Git operations from Python without shelling out. Used by the auto-tune agent to `git add` + `git commit` updated prompt files. Current stable is 3.1.46 (Jan 2026). |

**Verdict on scikit-learn:** Use `sklearn.metrics.brier_score_loss`. Do NOT implement the formula manually — off-by-one errors in binary classification handling are common. The function handles the `(1/N) * Σ(f - o)²` formula correctly including edge cases. Use `y_proba` parameter (not deprecated `y_prob`).

**Verdict on GitPython:** Only needed for auto-tune agent's git commit step. If you prefer no extra dependency, `subprocess.run(["git", "add", ..., "git", "commit", ...])` is a valid alternative. GitPython is cleaner for error handling and return values.

### No New Frontend Dependencies

The Brier score chart reuses the existing Recharts `LineChart` component — no new npm packages needed. The existing `CalibrationChart.tsx` component will be extended, not replaced.

### No New Scheduling Infrastructure

Auto-tune and re-eval agents are invoked via Windows Task Scheduler calling `claude -p ... < prompts/auto-tune-task.md`. This is a subprocess call, not an APScheduler job. Rationale: Claude Code sessions need a clean process context, not one inherited from a running Python daemon.

---

## Parallel Analysis (A1) — No New Libraries

The existing `claude_runner.py` already uses `asyncio.run_in_executor` + `loop.run_in_executor`. Parallelism is implemented by wrapping Tier 1 calls in `asyncio.gather()` with an `asyncio.Semaphore`.

**Pattern:**
```python
# In pipeline.py — replace the sequential for-loop with:
sem = asyncio.Semaphore(int(os.environ.get("SCOUT_MAX_PARALLEL", "3")))

async def analyze_one(candidate):
    async with sem:
        return await self._claude_runner.run_tier1(candidate)

results = await asyncio.gather(*[analyze_one(c) for c in candidates], return_exceptions=True)
```

**Windows note (MEDIUM confidence):** `asyncio.run_in_executor` uses `ThreadPoolExecutor` by default. On Windows, `ProactorEventLoop` is the default (Python 3.8+), which supports subprocess. The existing `subprocess.run(shell=True)` inside `run_in_executor` is safe for concurrency — each call runs in its own thread. No changes to the subprocess invocation needed.

**Semaphore value:** Start at 3. Each Claude subprocess consumes ~200MB RAM and one API connection. At 3 concurrent, a 500-market scan drops from ~60 min to ~20 min (3x speedup). Do not set higher than 5 without testing memory pressure on the Windows host.

---

## Token Usage Tracking (A2) — No New Libraries

The Claude CLI JSON response already contains the usage data. The existing `_extract_json` in `claude_runner.py` parses the outer JSON wrapper. The `usage` field is present on the wrapper object.

**Actual JSON response schema** (confirmed via official Agent SDK docs, HIGH confidence):
```json
{
  "type": "result",
  "subtype": "success",
  "result": "{ ...AI analysis JSON... }",
  "total_cost_usd": 0.0045,
  "session_id": "...",
  "usage": {
    "input_tokens": 1200,
    "output_tokens": 350,
    "cache_creation_input_tokens": 0,
    "cache_read_input_tokens": 0
  }
}
```

**Integration point:** In `claude_runner.py`, the `invoke()` method parses `data["result"]` but currently discards `data["total_cost_usd"]` and `data["usage"]`. Extend `ClaudeAnalysis` dataclass or return a wrapper that carries these fields alongside the analysis.

**Recommended approach:** Return a `(ClaudeAnalysis | None, TokenUsage)` tuple from `invoke()`, where `TokenUsage` is a simple dataclass. Accumulate in `AnalysisPipeline.run()` and log at the end.

---

## Brier Score Tracking (C1) — scikit-learn

**Data already exists:** `calibration_logs` table has `ai_probability`, `actual_outcome`, `condition_id`. `markets` table has `category`.

**New DB column needed:** `calibration_logs.category` — add via SQLAlchemy migration (ALTER TABLE or recreate). Populated when writing calibration entries from the recommendation flow.

**Computation:**
```python
from sklearn.metrics import brier_score_loss

# For each category with resolved markets:
score = brier_score_loss(y_true, y_proba)
# y_true: list of 0.0/1.0 outcomes
# y_proba: list of AI probability estimates (0-1 floats, NOT integers)
```

**Important:** Current `ai_probability` in DB is stored as integer (1-99). Divide by 100 before passing to `brier_score_loss`. Do not change the storage format — the conversion is cheap and changing storage would break existing queries.

**No minimum sample size guard:** Brier score is meaningless with < 5 resolved markets per category. Add a `MIN_CALIBRATION_SAMPLES = 5` guard before computing — display "insufficient data" otherwise.

---

## Nightly Auto-Tune Agent (C2) — Claude Code as Subprocess

**The agent IS the Claude CLI.** No new Python library for the agent itself.

**Invocation pattern:**
```python
# scout/cli/bridge.py or a standalone script
cmd = [
    _CLAUDE_BIN,
    "--bare",                          # skip hooks/CLAUDE.md for clean execution
    "-p",
    "--model", "opus",
    "--dangerously-skip-permissions",
    "--output-format", "json",
    "--max-turns", "10",               # guard against runaway execution
    "--max-budget-usd", "2.00",        # cost ceiling per nightly run
]
# pipe prompts/auto-tune-task.md as stdin
result = subprocess.run(cmd, input=task_prompt, ...)
```

**Key flags for autonomous agents:**
- `--bare`: Recommended for scripted calls (avoids loading local ~/.claude config which could differ between machines). Confirmed in official docs.
- `--max-turns`: Hard stop on agentic loop. Without it, a confused agent can run indefinitely.
- `--max-budget-usd`: Hard cost ceiling. Prevents runaway Opus spend on a nightly cron.
- `--dangerously-skip-permissions`: Required for headless operation. The agent needs to read/write prompt files.

**Prompt versioning — pure filesystem + git:**
- Save to `prompts/versions/tier1_scan_YYYYMMDD_HHMMSS.md`
- Copy to `prompts/tier1_scan.md` (active prompt)
- Git commit via GitPython or subprocess

No dedicated prompt management framework needed. The files ARE the version history. Git IS the version control.

---

## Position Re-Evaluation Agent (C3) — Claude Code as Subprocess

Same invocation pattern as auto-tune agent above. Same `--bare --max-turns --max-budget-usd` flags apply.

**New bridge commands needed:**
- `scout export-positions` — dumps open positions as JSON to stdout (no new libraries)
- `scout import-reeval` — reads JSON from stdin, writes re-evaluation records to DB (no new libraries)

**JSON format for agent I/O:** Use Python's stdlib `json` module (already imported everywhere). No new serialization library.

---

## What NOT to Add

| Avoid | Why | What to Use Instead |
|-------|-----|---------------------|
| LangChain / LlamaIndex | Adds a 50+ dependency tree for abstraction that hides what the agent is doing; overkill for prompt file management | Direct subprocess + file I/O |
| PromptLayer / Weights & Biases | External SaaS for prompt tracking; adds network dependency and account management | Git + `prompts/versions/` directory |
| numpy (directly) | scikit-learn pulls it in as a dependency; no need to pin numpy separately | Let scikit-learn manage numpy version |
| asyncio.create_subprocess_exec | More complex API than run_in_executor for this use case; also requires ProactorEventLoop on Windows which is already the default but adds complexity | `subprocess.run` inside `loop.run_in_executor` (existing pattern) |
| APScheduler for auto-tune/reeval | These agents need a clean process context, not one inside the running FastAPI daemon | Windows Task Scheduler calling the script directly |
| DSPy | Replaces prompt files with compiled signatures; incompatible with the file-versioning approach in the brief | Plain markdown prompt files with git versioning |
| Redis / Celery | Distributed queue for a single-machine personal tool | In-process asyncio.Semaphore for parallelism |
| Any vector DB (ChromaDB, Pinecone) | No RAG needed — prompts are fed directly to Claude | Direct Claude CLI calls |

---

## Installation (New Dependencies Only)

```bash
# Add to existing pyproject.toml dependencies:
uv add "scikit-learn>=1.6,<2.0"
uv add "GitPython>=3.1.40,<4.0"

# Verify no conflicts (python-telegram-bot pins httpx; scikit-learn has no httpx dep)
uv tree
```

**No frontend npm additions needed.**

---

## Integration Points with Existing Stack

| New Feature | Integrates With | Integration Method |
|-------------|----------------|--------------------|
| Parallel analysis | `pipeline.py` Tier 1 loop | Replace `for` loop with `asyncio.gather` + `Semaphore` |
| Token tracking | `claude_runner.py` `invoke()` | Parse `total_cost_usd` + `usage` from outer JSON wrapper |
| Brier score | `calibration.py` + `CalibrationChart.tsx` | New `compute_brier_by_category()` function; existing Recharts `LineChart` |
| Auto-tune agent | `cli/bridge.py` + `prompts/` | New `export-calibration` Click command; subprocess call to Claude CLI |
| Re-eval agent | `cli/bridge.py` + `notifications/telegram.py` | New `export-positions` / `import-reeval` commands; reuse existing `send_message()` |
| Prompt versioning | `prompts/versions/` + git | GitPython commit after each auto-tune run |

---

## Version Compatibility (New)

| Package | Compatible With | Notes |
|---------|-----------------|-------|
| scikit-learn 1.6-1.8 | Python 3.12 | Fully supported. Uses `y_proba` not deprecated `y_prob`. |
| scikit-learn 1.6-1.8 | numpy (any recent) | scikit-learn manages numpy version; do not pin numpy separately |
| GitPython 3.1.46 | Python 3.12 | Fully supported. Requires git binary in PATH (already present on dev machine). |
| asyncio.Semaphore | Python 3.12 | stdlib, no version concern |

---

## Sources

- [Claude Code Agent SDK — cost-tracking](https://platform.claude.com/docs/en/agent-sdk/cost-tracking) — confirmed `total_cost_usd` + `usage` fields in JSON response (HIGH confidence)
- [Claude Code CLI reference](https://code.claude.com/docs/en/cli-reference) — confirmed `--bare`, `--max-turns`, `--max-budget-usd` flags (HIGH confidence)
- [Claude Code headless docs](https://code.claude.com/docs/en/headless) — confirmed `-p --output-format json` response schema (HIGH confidence)
- [scikit-learn 1.8.0 docs — brier_score_loss](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.brier_score_loss.html) — confirmed function signature, `y_proba` parameter (HIGH confidence)
- [GitPython 3.1.46 PyPI](https://pypi.org/project/GitPython/) — version confirmed Jan 2026 (HIGH confidence)
- [Python asyncio-sync docs](https://docs.python.org/3/library/asyncio-sync.html) — Semaphore pattern confirmed (HIGH confidence)
- [Python asyncio-subprocess docs 3.12](https://docs.python.org/3.12/library/asyncio-subprocess.html) — Windows ProactorEventLoop compatibility confirmed (HIGH confidence)
- [scikit-learn PyPI](https://pypi.org/project/scikit-learn/) — v1.8.0 is current stable as of March 2026 (HIGH confidence)

---
*Stack research for: Polymarket Scout v1.1 — self-improving intelligence additions*
*Researched: 2026-03-30*
