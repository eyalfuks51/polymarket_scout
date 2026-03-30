# Pitfalls Research

**Domain:** Polymarket Scout v1.1 — Parallel AI Execution, Self-Improving Prompt Loops, Brier Scoring, Autonomous Agents
**Researched:** 2026-03-30
**Confidence:** HIGH (verified against official docs, GitHub issues, and peer-reviewed research where available; training data used for well-known patterns, flagged as MEDIUM)

> **Note:** This file replaces and supersedes the v1.0 PITFALLS.md, which covered general prediction market pitfalls (anchoring, order book staleness, paper trading slippage). Those pitfalls remain valid. This file focuses exclusively on pitfalls introduced by v1.1 features.

---

## Critical Pitfalls

### Pitfall 1: SQLAlchemy Session Shared Across Parallel Threads

**What goes wrong:**
The current `AnalysisPipeline` receives a single `Session` object at construction time and uses it throughout the run. When parallel execution is added (`asyncio.gather` + semaphore), multiple concurrent tasks share the same session. SQLAlchemy Session is explicitly **not thread-safe** — its identity map is stateful and will be corrupted by concurrent access. Symptoms include `DetachedInstanceError`, silent data corruption, and intermittent `SQLITE_BUSY` even with WAL mode.

**Why it happens:**
The v1.0 pipeline was sequential — one `await` at a time, one thread. Adding `asyncio.gather` with `run_in_executor` spawns multiple OS threads for Claude CLI subprocesses, all of which can call back into the coroutine's continuation and touch the shared session. The developer assumes asyncio = single-threaded and forgets that `run_in_executor` breaks that assumption.

**How to avoid:**
Each parallel analysis task must create its own Session from the engine, not receive a shared one. Move from `session: Session` injection to `engine: Engine` injection in the pipeline; let each worker call `get_session()` locally. Pattern:
```python
async def _analyze_one(self, candidate: dict) -> dict | None:
    session = get_session()   # own session per task
    try:
        ...
    finally:
        session.close()
```
The `open_positions` count needed by the rules engine should be fetched once before launching parallel tasks, cached as an integer, and passed in — not re-queried per task.

**Warning signs:**
- `sqlalchemy.orm.exc.DetachedInstanceError` in logs
- Intermittent `OperationalError: database is locked` despite WAL + 30s timeout
- Position counts or calibration logs that are missing or duplicated non-deterministically

**Phase to address:**
Phase 2 (Parallel Analysis — A1)

---

### Pitfall 2: ThreadPoolExecutor Exhaustion Under Parallel Claude CLI Calls

**What goes wrong:**
`asyncio.run_in_executor(None, ...)` uses the event loop's **default** ThreadPoolExecutor. On Python 3.12, the default pool size is `min(32, cpu_count + 4)`. If `SCOUT_MAX_PARALLEL=3` and each Claude call takes 60–180 seconds, three threads are occupied for the full duration. Other background tasks (whale tracker HTTP calls, portfolio update) that also use `run_in_executor` will queue behind them and appear to hang or time out — not because of any logic error but because the thread pool is saturated.

**Why it happens:**
The default executor is shared across all `run_in_executor` calls in the process. Each Claude subprocess holds a thread for its entire runtime (60–180s), not just for CPU work. The developer sets `SCOUT_MAX_PARALLEL=3` believing only 3 threads will be used, not realizing the pool also serves other I/O.

**How to avoid:**
Create a **dedicated** `ThreadPoolExecutor` for Claude CLI calls, sized to `SCOUT_MAX_PARALLEL + 1`. Pass it explicitly to `run_in_executor`. Leave the default pool free for other I/O:
```python
self._claude_executor = ThreadPoolExecutor(
    max_workers=int(os.environ.get("SCOUT_MAX_PARALLEL", "3")) + 1,
    thread_name_prefix="claude_worker",
)
result = await loop.run_in_executor(self._claude_executor, functools.partial(...))
```
Shut down the executor in `pipeline.close()`.

**Warning signs:**
- Whale tracker HTTP calls timing out during parallel scan runs
- `asyncio` warnings about coroutines taking > N seconds
- Scan runtime not improving proportionally to parallelism (e.g., 3x parallel → only 1.5x speedup)

**Phase to address:**
Phase 2 (Parallel Analysis — A1)

---

### Pitfall 3: Semaphore Placed at the Wrong Level — Rate Limiting Not Applied

**What goes wrong:**
The developer adds `asyncio.Semaphore(max_parallel)` around the Claude invocation function (`invoke()`), but the semaphore context only covers the `asyncio.gather` task, not the actual subprocess execution. Because the subprocess runs in a thread (not in the event loop), the semaphore is acquired and released almost instantly before the thread even starts. Result: all 3 tasks fire their subprocesses simultaneously (correct), but if `SCOUT_MAX_PARALLEL` is set high (e.g., 10), all 10 fire at once — defeating the purpose.

More subtly: if the semaphore is placed inside `run_in_executor`, it is called from a thread, and `asyncio.Semaphore` is **not thread-safe** — this causes silent race conditions on the semaphore's internal counter.

**Why it happens:**
Mixing asyncio primitives with thread-based execution is non-obvious. Official Python docs warn that asyncio primitives must not be used for OS thread synchronization, but this is easy to miss.

**How to avoid:**
Place the semaphore in the **coroutine** that calls `run_in_executor`, wrapping the entire `await run_in_executor(...)` call — not inside the function passed to the executor:
```python
async def _invoke_with_semaphore(self, semaphore, prompt, model):
    async with semaphore:               # acquired in event loop thread (safe)
        return await loop.run_in_executor(
            self._claude_executor,
            functools.partial(subprocess.run, ...)
        )
```
This way the semaphore is only ever touched from the event loop thread.

**Warning signs:**
- More Claude processes running simultaneously than `SCOUT_MAX_PARALLEL` (check with `psutil`)
- `ValueError: semaphore count exceeded max` exceptions
- Unpredictable parallelism — sometimes 1 process, sometimes 5

**Phase to address:**
Phase 2 (Parallel Analysis — A1)

---

### Pitfall 4: Claude CLI Zombie Processes Accumulating on Windows

**What goes wrong:**
On Windows, if a Claude CLI subprocess times out or errors, the `subprocess.run` call with `timeout=` raises `TimeoutExpired`, but the child process is not guaranteed to be terminated. Repeated scan runs accumulate orphaned `claude.cmd` processes that hold file handles and memory. This is a documented issue in `anthropics/claude-code` GitHub Issue #18666: zombie Claude processes consume 60–70% CPU and eventually block new connection attempts.

**Why it happens:**
`subprocess.run(..., timeout=N)` raises the exception but only calls `process.kill()` after the exception is raised — and on Windows, `kill()` may not reliably terminate the subprocess tree (child processes of claude.cmd may linger). In parallel mode with 3 concurrent workers, if all 3 time out, 3 zombie processes are left per failed scan.

**How to avoid:**
Wrap all `subprocess.run` calls in explicit try/finally that calls `process.kill()` and then `process.wait()`. Use `subprocess.Popen` instead of `subprocess.run` for finer lifecycle control:
```python
proc = subprocess.Popen(cmd, ...)
try:
    stdout, stderr = proc.communicate(input=prompt, timeout=self.timeout)
except subprocess.TimeoutExpired:
    proc.kill()
    proc.wait()   # reaps the zombie
    logger.error("Claude CLI timed out")
    return None
```
Add a periodic health check that logs the count of running `claude` processes (`psutil.process_iter()`). Alert if count exceeds `SCOUT_MAX_PARALLEL * 2`.

**Warning signs:**
- `tasklist | findstr claude` showing processes that persist after scan completes
- Machine RAM climbing over multiple scan runs
- New scan attempts taking longer than expected (process table congestion)

**Phase to address:**
Phase 2 (Parallel Analysis — A1)

---

### Pitfall 5: Auto-Tune Agent Overwrites Prompts Based on Insufficient Data

**What goes wrong:**
The nightly auto-tune agent runs after every night and modifies `tier1_scan.md` based on calibration data. If only 3–5 markets have resolved in a category (e.g., "crypto"), the correction factor computed from those 5 data points has extreme variance. Brier score on 5 samples has a standard error of ~0.07 — the agent might see `sports bias = -0.15` when the true bias is near zero. The next morning, the prompt tells Claude to artificially lower all sports estimates by 15%, which introduces real bias into a previously unbiased prompt.

**Why it happens:**
The agent is designed to be "self-improving" and has permission to write files. It will find patterns in the data and report them — even if those patterns are noise. Without a minimum sample size gate, every calibration finding gets applied.

**How to avoid:**
Enforce a **minimum resolved-market threshold** before allowing corrections per category: require at least 20 resolved markets in a category before applying any correction factor for that category. Below that threshold, the correction JSON should contain `{"sports": {"bias": null, "note": "insufficient data — N=3, minimum 20 required"}}`. The prompt rewrite step must check for `null` bias and skip that category's adjustment entirely. Build this gate into `auto-tune-task.md` as an explicit instruction.

**Warning signs:**
- Correction factors changing dramatically (>10%) between consecutive nights
- Edge values dropping to near-zero after an auto-tune run
- AI estimates for sports/politics clustering at unusual values after prompt update

**Phase to address:**
Phase 4 (Auto-Tune Agent — C2)

---

### Pitfall 6: Circular Dependency — Auto-Tune Degrades What It Measures

**What goes wrong:**
The auto-tune loop reads calibration data, computes bias, and rewrites the prompt. The rewritten prompt produces new estimates. The new estimates are logged as calibration data. If the rewrite introduces new bias (see Pitfall 5), the next auto-tune run will find that bias and try to correct it — possibly overcorrecting. This circular feedback loop can cause prompt quality to oscillate or drift monotonically toward extreme probability estimates over multiple weeks.

**Why it happens:**
Each auto-tune iteration changes the measurement instrument (the prompt) while also producing the thing being measured (predictions). The system has no fixed reference to detect whether the prompt is improving or degrading. It can only compare Brier scores, but if the sample of resolved markets changes each night (different categories resolving), Brier score changes may reflect dataset shift rather than prompt quality changes.

**How to avoid:**
Three safeguards:
1. **Version locking**: Save each prompt version with timestamp in `prompts/versions/`. Add a git auto-commit with diff. If the Brier score on a held-out test set (use the last 10 resolved markets as validation) *worsens* after a tune, restore the previous version automatically.
2. **Change bounds**: Cap correction factors at ±10% per category per run. Refuse to apply any single-run correction > 10 percentage points. This limits the damage from a bad calibration sample.
3. **Human review gate** (optional but recommended for early weeks): The auto-tune agent generates a proposed diff but requires a manual `scout apply-tune` command before it is applied. Remove the gate once the system has demonstrated stable improvement over 4 weeks.

**Warning signs:**
- Correction factors flipping sign between consecutive nights (e.g., sports was -0.15, now +0.12)
- Brier score trending worse over multiple weeks despite more data
- All probability estimates from Claude clustering near 50% (maximum entropy — means the prompt is fighting itself)

**Phase to address:**
Phase 4 (Auto-Tune Agent — C2)

---

### Pitfall 7: Brier Score Computed on a Biased Sample (Selection Effect)

**What goes wrong:**
The calibration log only records predictions for markets where the pipeline executed a paper trade — i.e., markets that passed the rules engine (min edge, min confidence, min liquidity). This is a **selected sample**, not a random sample. The rules engine selects markets where the AI is most confident and disagrees most with the market. Computing Brier score on this selected sample will produce an optimistic estimate of AI calibration quality, because easy predictions (where the AI agrees with the market) are excluded.

Worse: prioritizing short-term markets for calibration (Feature B2) compounds this. Short-term markets tend to be less uncertain (outcome is already largely determined), so the AI will appear well-calibrated on them simply because there is less uncertainty, not because the probability estimation is good.

**Why it happens:**
Calibration logging was added as a side effect of trade execution. It never had a mandate to track all predictions — only traded predictions. The developer assumes Brier score on traded positions = Brier score on all predictions.

**How to avoid:**
Log calibration data for **all** markets that receive a Tier 1 analysis result, not just those that result in trades. Add a separate `calibration_logs` insert path in the pipeline that fires after Tier 1, before the rules engine filters. Tag rows with `source: "tier1_unfiltered"` vs `source: "traded"`. Report Brier score separately for each group. Use the `"tier1_unfiltered"` Brier score for prompt tuning — it is less biased.

**Warning signs:**
- Brier score on traded positions looks excellent (< 0.15) but win rate on paper trades is still near 50%
- Short-term market Brier score is significantly better than long-term without any prompt changes
- Calibration chart shows different curves for different categories but trade win rate doesn't correlate

**Phase to address:**
Phase 3 (Calibration Infrastructure — C1, B2)

---

### Pitfall 8: Token Usage Parsing Fails Silently on Output Format Changes

**What goes wrong:**
Token usage tracking relies on parsing the `usage` and `total_cost_usd` fields from the Claude CLI JSON response. The current code wraps the subprocess result parsing in `_extract_json` which handles several formats, but the `usage` field is only present in the outer JSON envelope (the `{"result": ..., "usage": {...}}` wrapper). If the `--output-format json` response structure changes — or if the invocation fails partway through and returns a partial response — the usage data will be silently `None`, and the tracking code will not log any usage stats for that run.

**Why it happens:**
The `invoke()` method currently discards the outer envelope after extracting `result`. The usage data inside that envelope is thrown away. Developers add token tracking as an afterthought, not realizing the data was always there but never captured.

**How to avoid:**
Before discarding the outer JSON envelope, extract and return the `usage` field alongside the `ClaudeAnalysis` result. Change `invoke()` to return a `tuple[ClaudeAnalysis | None, dict | None]` where the second element is the raw usage dict. Accumulate usage across all calls in the pipeline; log the summary at the end. Do not fail hard if `usage` is missing — log a warning and continue.

**Warning signs:**
- Token usage summary showing 0 tokens for a run that clearly produced analysis results
- `total_cost_usd` appearing as $0.00 in Telegram digest
- Usage stats that are inconsistent between runs (present sometimes, missing others)

**Phase to address:**
Phase 2 (Token Usage Tracking — A2)

---

### Pitfall 9: Position Re-Evaluation Agent Triggers False-Positive Alerts at Scale

**What goes wrong:**
The re-evaluation agent runs Claude on each open position independently, asking "has the probability changed by >10%?" If there are 15 open positions and Claude estimates a 10–15% change on 4–5 of them based on ambiguous news, the user receives 4–5 Telegram alerts in rapid succession. Since the original estimate is in the `positions` table but the new estimate comes from a fresh Claude invocation (no shared context with the original tier2 analysis), the two estimates are not directly comparable — the new estimate may differ by 10% simply due to Claude's inherent variance on the same question, not because any news changed.

**Why it happens:**
LLMs have non-deterministic output even at temperature=0 in some implementations. The variance of a single Claude probability estimate on a medium-uncertainty question (30–70% range) can be ±5–8 percentage points on repeated calls. An alert threshold of 10% change means roughly 1-in-4 positions will trigger an alert every day due to noise alone.

**How to avoid:**
Two mitigations: (1) **Raise the threshold**: use 15% change as the alert threshold, not 10%. (2) **Require explicit news evidence**: the re-evaluation prompt should only generate a re-estimate if it finds a specific, dated news item published since the original prediction. If no new news found, return `{"changed": false}` without a probability estimate. This prevents pure-noise alerts when no new information exists.

**Warning signs:**
- Telegram flooded with re-evaluation alerts on days with no major news
- The same position appearing in multiple consecutive daily re-evaluation alerts with oscillating estimates
- User muting the Telegram bot — the final failure mode

**Phase to address:**
Phase 4 (Position Re-Evaluation Agent — C3)

---

### Pitfall 10: Short-Term Market Boost Creates Perverse Incentives in Portfolio

**What goes wrong:**
Adding a `SCOUT_SHORT_TERM_BOOST=1.5` multiplier on composite scores for markets expiring within 30 days inflates their ranking. This means the system preferentially takes positions in markets that are about to expire. If these markets are already highly liquid and efficiently priced (which short-term markets tend to be — see Polymarket research confirming better calibration near resolution), the AI has *less* edge on them, not more. The boost creates a portfolio biased toward short-term positions with smaller actual edges, while filtering out longer-term positions that may have genuine mispricing.

**Why it happens:**
The rationale for the boost is faster calibration feedback, not better edge. But the composite score is also the primary filter for trade execution. Conflating "good for calibration" with "good for trading" in the same score produces suboptimal trade selection.

**How to avoid:**
Decouple calibration priority from trade execution priority. Add a separate `calibration_priority` field to analyzed markets — set it high for short-term markets — but do not include it in `composite_score`. Instead, use it only for logging and display: show short-term markets prominently in the calibration chart. Only apply the boost if the market also has demonstrable edge (e.g., `edge > 0.05` before the boost is applied) to avoid prioritizing efficiently-priced short-term markets.

**Warning signs:**
- Portfolio filled entirely with markets expiring within 2 weeks
- Average edge on open positions dropping after B2 is deployed
- Long-term high-conviction opportunities consistently ranked below mediocre short-term markets

**Phase to address:**
Phase 3 (Short-Term Market Priority — B2)

---

## Technical Debt Patterns

| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
|----------|-------------------|----------------|-----------------|
| Single shared Session in parallel pipeline | No refactoring of pipeline constructor | Silent data corruption under concurrency; eventually crashes | Never — fix before enabling parallelism |
| Auto-tune applies corrections on <5 resolved markets | Agent looks "active" after first run | Prompt quality degrades toward noise; erases real signal | Never — gate on N>=20 |
| Correction factors stored only in JSON file | Simple implementation | File gets overwritten; no history; can't rollback after bad tune | Only if git-committed with every write (auto-commit in agent flow) |
| Calibration only on traded positions | No pipeline changes needed | Brier score is selection-biased; tuning the wrong signal | OK for v1.1 if noted, but fix before using Brier score for live trading decisions |
| Token tracking via best-effort field parsing | Fast to add | Miss real cost on parse failures; budget tracking unreliable | Acceptable if warning is logged on missing data |

---

## Integration Gotchas

| Integration | Common Mistake | Correct Approach |
|-------------|----------------|------------------|
| Claude CLI + asyncio + Windows | Using `asyncio.create_subprocess_exec` directly — hangs on Windows stdin buffering (GitHub Issue anthropics/claude-agent-sdk-python #208) | Use `subprocess.run` via `run_in_executor` (already implemented correctly in v1.0) — do not switch to asyncio subprocess API |
| Claude CLI JSON output | Parsing `result` field and discarding envelope | Extract `usage` from envelope before discarding; return alongside analysis |
| SQLAlchemy + ThreadPoolExecutor | Passing `Session` into thread-pool tasks | Pass `Engine` only; each thread creates its own session |
| SQLite WAL + parallel writes | Assuming WAL eliminates write conflicts | WAL allows 1 concurrent writer. With 3 parallel tasks doing DB writes, still need write serialization. Use session-per-task with immediate commit to minimize contention window |
| Windows Task Scheduler + Claude CLI | Scheduler runs without the correct PATH, can't find `claude.cmd` | Use full absolute path to `claude.cmd` in the task definition; log `_CLAUDE_BIN` at startup to verify |
| Auto-tune git commit | Agent commits with no user email/name configured on machine | Set `git config user.email` and `git config user.name` in project repo before expecting auto-commits to succeed |

---

## Performance Traps

| Trap | Symptoms | Prevention | When It Breaks |
|------|----------|------------|----------------|
| `asyncio.gather` on 100+ candidates without semaphore | 100 Claude processes spawn simultaneously; machine OOM kills Python | Always use `asyncio.Semaphore(SCOUT_MAX_PARALLEL)` | Immediately on any run with >10 candidates |
| ThreadPool default executor shared with Claude workers | Whale tracker HTTP calls queue behind 3-minute Claude threads | Dedicated `ThreadPoolExecutor` for Claude calls | When > 4 parallel Claude calls overlap with other I/O tasks |
| Nightly auto-tune + morning scan overlap | Both try to write `tier1_scan.md` simultaneously; scan reads half-written prompt | Use a lock file; auto-tune writes to temp file, then renames atomically | If scheduler timing drifts (auto-tune takes > 6h) |
| Per-run Brier score recalculated from all logs | Brier query scans full `calibration_logs` table on every API call | Compute once per pipeline run; cache in `portfolio_snapshots` or as a separate Brier table | > 10,000 calibration rows (unlikely in v1.1 timeframe) |

---

## Security Mistakes

| Mistake | Risk | Prevention |
|---------|------|------------|
| Auto-tune agent writes arbitrary content to `tier1_scan.md` | Prompt injection if calibration data contains adversarial market descriptions | Validate correction_factors.json schema before applying; sanity-check that the rewritten prompt still contains the mandatory CRITICAL RULES section |
| Claude agent runs with `--dangerously-skip-permissions` in scheduled task | Agent can read/write any file on the machine | This is unavoidable for the auto-tune use case; ensure the auto-tune task prompt explicitly bounds what files it may write (`prompts/` only) |
| Correction factors JSON stored in `data/` next to SQLite DB | A corrupted DB restore might overwrite correction_factors.json with old version | Store `data/correction_factors.json` in git (already planned via auto-commit) — git is the authoritative source |

---

## "Looks Done But Isn't" Checklist

- [ ] **Parallel analysis:** Verify each worker task creates its own Session — check logs for `DetachedInstanceError` and confirm DB write counts match expectation
- [ ] **Token tracking:** Check Telegram daily digest for a run where one Claude call times out — verify the token summary still appears (even if partial), not silently missing
- [ ] **Auto-tune agent:** Confirm auto-tune does NOT rewrite the prompt when `N < 20` for all categories — test with fresh DB that has zero resolved markets
- [ ] **Brier per category:** Confirm the chart shows all 5 categories, not just categories with resolved markets — empty categories should show "no data" rather than disappearing from the chart
- [ ] **Re-eval agent:** Confirm the agent returns `{"changed": false}` on a market with no recent news, and that no Telegram alert is sent in that case
- [ ] **Short-term boost:** Confirm long-term markets with edge > 10% still beat short-term markets with edge 3% even after the boost is applied — test with contrived data
- [ ] **Zombie process cleanup:** After a scan with 1 timeout-forced kill, verify `tasklist | findstr claude` returns 0 processes
- [ ] **Prompt versioning:** After an auto-tune run, confirm `prompts/versions/` contains a new file and `git log` shows an auto-commit with the correct message format
- [ ] **Duplicate position prevention:** Run two consecutive scans in rapid succession on the same market — confirm the second scan does not open a second position

---

## Recovery Strategies

| Pitfall | Recovery Cost | Recovery Steps |
|---------|---------------|----------------|
| Session corruption from parallel access | MEDIUM | Stop scan; run `sqlite3 scout.db "PRAGMA integrity_check"` — if fails, restore from last good backup in `data/`; fix session-per-task before re-enabling parallelism |
| Bad auto-tune prompt (Brier score spikes) | LOW | `git checkout prompts/tier1_scan.md` to restore previous version; delete `data/correction_factors.json`; next auto-tune run starts fresh |
| Zombie Claude processes accumulating | LOW | `taskkill /f /im claude.cmd` on Windows; add explicit process cleanup to pipeline `close()` method |
| Auto-tune overwrote prompt with garbage | LOW | Restore from `prompts/versions/` — the auto-commit provides a rollback point for any version |
| Re-eval flood of false-positive alerts | LOW | Temporarily set `SCOUT_REEVAL_THRESHOLD=0.25` in `.env` to silence alerts; fix news detection logic; reset threshold |
| Brier score appears perfect but win rate is poor | MEDIUM | Audit `calibration_logs` — confirm `source` tagging is implemented; recalculate Brier on `tier1_unfiltered` rows only; adjust prompt tuning target |

---

## Pitfall-to-Phase Mapping

| Pitfall | Prevention Phase | Verification |
|---------|------------------|--------------|
| Session shared across parallel threads (Pitfall 1) | Phase 2: Parallel Analysis (A1) | Run scan with `SCOUT_MAX_PARALLEL=3`; check for `DetachedInstanceError` in logs; confirm position counts are correct |
| ThreadPool exhaustion (Pitfall 2) | Phase 2: Parallel Analysis (A1) | Time whale tracker calls during a parallel scan; confirm no timeout increase |
| Semaphore at wrong level (Pitfall 3) | Phase 2: Parallel Analysis (A1) | Monitor running claude processes during scan; confirm count never exceeds `SCOUT_MAX_PARALLEL` |
| Zombie processes on Windows (Pitfall 4) | Phase 2: Parallel Analysis (A1) | Induce a timeout; verify `tasklist` shows 0 claude.cmd after pipeline close |
| Auto-tune on insufficient data (Pitfall 5) | Phase 4: Auto-Tune Agent (C2) | Run auto-tune with empty DB; confirm no corrections applied; confirm `correction_factors.json` contains `null` biases |
| Auto-tune circular feedback drift (Pitfall 6) | Phase 4: Auto-Tune Agent (C2) | Inspect correction_factors.json after 3 nightly runs; confirm no factor exceeds ±10% |
| Brier score selection bias (Pitfall 7) | Phase 3: Calibration Infrastructure (C1) | Confirm `calibration_logs` has rows with `source="tier1_unfiltered"` after a scan that produces no trades |
| Token tracking silent failure (Pitfall 8) | Phase 2: Token Tracking (A2) | Force a Claude timeout; check Telegram digest for partial usage stats |
| Re-eval false positives (Pitfall 9) | Phase 4: Re-Evaluation Agent (C3) | Run re-eval on a position with no recent news; confirm no Telegram alert sent |
| Short-term boost perverse incentives (Pitfall 10) | Phase 3: Short-Term Priority (B2) | Verify composite_score calculation excludes calibration_priority field; verify trade selection is not dominated by soon-expiring markets |

---

## Sources

- SQLAlchemy session thread safety: [Session Basics — SQLAlchemy 2.0 Documentation](https://docs.sqlalchemy.org/en/20/orm/session_basics.html); [SQLAlchemy Discussion #10362](https://github.com/sqlalchemy/sqlalchemy/discussions/10362)
- Windows subprocess hang (Claude SDK): [anthropics/claude-agent-sdk-python Issue #208](https://github.com/anthropics/claude-agent-sdk-python/issues/208)
- Zombie Claude processes: [anthropics/claude-code Issue #18666](https://github.com/anthropics/claude-code/issues/18666); [Issue #1481 background subprocess hang](https://github.com/anthropics/claude-code/issues/1481)
- Asyncio semaphore thread safety: [Python asyncio-sync documentation](https://docs.python.org/3/library/asyncio-sync.html); [Avoiding Race Conditions in Python 2025](https://medium.com/pythoneers/avoiding-race-conditions-in-python-in-2025-best-practices-for-async-and-threads-4e006579a622)
- SQLite WAL single writer limitation: [SQLite WAL Documentation](https://www.sqlite.org/wal.html); [SQLITE_BUSY despite timeout](https://berthug.eu/articles/posts/a-brief-post-on-sqlite3-database-locked-despite-timeout/)
- ThreadPoolExecutor defaults Python 3.12+: [concurrent.futures — Python docs](https://docs.python.org/3/library/concurrent.futures.html)
- Autonomous agent runaway cost / infinite loops: [Preventing Infinite Loops in Autonomous Agents](https://codieshub.com/for-ai/prevent-agent-loops-costs); [AI Agent Cost Control 2026](https://rocketedge.com/2026/03/15/your-ai-agent-bill-is-30x-higher-than-it-needs-to-be-the-6-tier-fix/)
- Brier score misconceptions and small sample issues: [On misconceptions about the Brier score](https://pmc.ncbi.nlm.nih.gov/articles/PMC12818272/); [Brier score Wikipedia](https://en.wikipedia.org/wiki/Brier_score)
- Prediction market calibration near resolution: [Do prediction markets produce well-calibrated probability forecasts? (Duke/Clemen)](https://people.duke.edu/~clemen/bio/Published%20Papers/45.PredictionMarkets-Page&Clemen-EJ-2013.pdf)
- Prompt versioning regression testing: [Prompt Testing in CI/CD 2025](https://promptbuilder.cc/blog/prompt-testing-versioning-ci-cd-2025); [Prompt Versioning Guide (agenta.ai)](https://agenta.ai/blog/prompt-versioning-guide)
- Polymarket CLOB API whale tracking: [Polymarket CLOB Trades Overview](https://docs.polymarket.com/developers/CLOB/trades/trades-overview); [Polymarket API Developer Guide 2026](https://rekko.ai/docs/guides/polymarket-api-guide)

---
*Pitfalls research for: Polymarket Scout v1.1 — Parallel AI, Self-Improving Prompts, Brier Scoring, Autonomous Agents*
*Researched: 2026-03-30*
