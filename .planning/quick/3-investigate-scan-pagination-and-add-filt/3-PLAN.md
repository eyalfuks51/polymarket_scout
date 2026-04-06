---
phase: quick-3
plan: 3
type: execute
wave: 1
depends_on: []
files_modified:
  - scout/pipeline.py
  - scout/clients/gamma.py
autonomous: true
requirements: []
must_haves:
  truths:
    - "scan_markets fetches all active markets, not just the first 500"
    - "At the end of each scan, a filter rejection breakdown is logged at INFO level"
    - "The breakdown shows counts per rejection category (category, time_horizon, liquidity, probability_band)"
  artifacts:
    - path: "scout/pipeline.py"
      provides: "Filter rejection breakdown summary logged after the scan loop"
    - path: "scout/clients/gamma.py"
      provides: "fetch_active_markets called with explicit large max_pages to avoid 500-market cap"
  key_links:
    - from: "scout/pipeline.py scan_markets"
      to: "gamma.fetch_active_markets"
      via: "max_pages argument"
      pattern: "fetch_active_markets\\(max_pages="
    - from: "scout/pipeline.py scan loop"
      to: "filter rejection counters"
      via: "rejection_reasons string matching"
      pattern: "filter_breakdown"
---

<objective>
Fix two scan quality issues: (1) the scan fetches at most 500 active markets due to the default max_pages=5 limit, and (2) there is no summary of WHY markets were rejected by structural filters, making it impossible to tune thresholds.

Purpose: Ensure full market coverage and visible filter diagnostics on every scan run.
Output: Updated pipeline.py with pagination fix + per-category rejection counters logged at INFO.
</objective>

<execution_context>
@C:/Users/Eyal/.claude/get-shit-done/workflows/execute-plan.md
@C:/Users/Eyal/.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@.planning/PROJECT.md

Key findings from investigation:

**Pagination issue (scout/clients/gamma.py:38):**
`fetch_active_markets(max_pages: int = 5)` — default is 5 pages × 100 markets = 500 markets cap.
`pipeline.py:225` calls `gamma.fetch_active_markets()` with NO argument — hits the 500-market cap.
Fix: pass `max_pages=50` explicitly at the call site in `_scan_markets_impl`.

**Filter breakdown issue (scout/pipeline.py:240-243):**
Each filtered-out market logs only at DEBUG level (`logger.debug("market %s filtered out")`).
No aggregated summary exists. The rejection_reasons strings from FilterResult contain the category label.
Fix: maintain per-category counters during the scan loop, log a single INFO summary after the loop.

**FilterResult.rejection_reasons string patterns (from scout/filters.py):**
- Category filter: `"Category ... not in allowed list"` — matches "not in allowed"
- Liquidity filter: `"Liquidity $... below"` — matches "Liquidity"
- Probability band: `"Market price ... outside ... probability band"` — matches "probability band"
- Time horizon (too soon): `"Resolution in ... days, below"` — matches "below"
- Time horizon (too far): `"Resolution in ... days, exceeds"` — matches "exceeds"
- No resolution date: `"No resolution date set"` — matches "No resolution date"

Use these string patterns for classification. A market may have multiple rejection reasons —
count EACH reason that matches, not just the first one.
</context>

<tasks>

<task type="auto">
  <name>Task 1: Fix pagination — pass max_pages=50 in scan_markets</name>
  <files>scout/pipeline.py</files>
  <action>
In `_scan_markets_impl` (scout/pipeline.py), find the call to `gamma.fetch_active_markets()` (line ~225).
Change it to `gamma.fetch_active_markets(max_pages=50)`.

This raises the cap from 500 to 5000 markets. 50 pages × 100 per page covers the full active market universe.

Also update the log line immediately after to reflect the source clearly:
```python
gamma_markets = await gamma.fetch_active_markets(max_pages=50)
logger.info("scan_markets: got %d raw markets from Gamma (max_pages=50)", len(gamma_markets))
```

No other changes needed in this task.
  </action>
  <verify>
    <automated>python -c "import ast, sys; tree = ast.parse(open('scout/pipeline.py').read()); print('syntax ok')"</automated>
  </verify>
  <done>grep confirms `fetch_active_markets(max_pages=50)` in pipeline.py</done>
</task>

<task type="auto">
  <name>Task 2: Add filter rejection breakdown counters and INFO summary log</name>
  <files>scout/pipeline.py</files>
  <action>
In `_scan_markets_impl`, add per-category counters before the market loop, increment them in the
filter-fail branch, then log a summary after the loop ends.

**Step 1 — Add counters before the `for gm in gamma_markets:` loop:**
```python
# Filter rejection counters — incremented per reason, logged after loop
_rej_category = 0
_rej_liquidity = 0
_rej_probability_band = 0
_rej_time_horizon = 0  # covers both too-soon and too-far and no-date cases
_rej_markets = 0       # total markets with at least one rejection reason
```

**Step 2 — In the `if not filter_result.passed:` branch**, after appending the AnalysisReport,
add the counter increments:
```python
_rej_markets += 1
for reason in filter_result.rejection_reasons:
    if "not in allowed" in reason:
        _rej_category += 1
    if "Liquidity" in reason:
        _rej_liquidity += 1
    if "probability band" in reason:
        _rej_probability_band += 1
    if "below" in reason or "exceeds" in reason or "No resolution date" in reason:
        _rej_time_horizon += 1
```

Note: these are `if`, not `elif` — a single rejection_reasons entry can match at most one category
but using `if` keeps it robust if wording ever changes.

**Step 3 — After the `for gm in gamma_markets:` loop ends (before the sort), add the summary log:**
```python
_total_fetched = len(gamma_markets)
_passed = sum(1 for r in reports if r.filter_result.passed)
logger.info(
    "scan_markets: filter breakdown — fetched=%d, passed=%d, rejected=%d "
    "(category=%d, liquidity=%d, probability_band=%d, time_horizon=%d)",
    _total_fetched,
    _passed,
    _rej_markets,
    _rej_category,
    _rej_liquidity,
    _rej_probability_band,
    _rej_time_horizon,
)
```

The existing `logger.debug` for individual market rejections stays unchanged.
  </action>
  <verify>
    <automated>python -c "import ast, sys; tree = ast.parse(open('scout/pipeline.py').read()); print('syntax ok')"</automated>
  </verify>
  <done>
grep confirms `filter breakdown` and `_rej_category` in pipeline.py.
Running `python -c "from scout.pipeline import scan_markets; print('import ok')"` succeeds.
  </done>
</task>

</tasks>

<verification>
After both tasks:
- `python -c "from scout.pipeline import scan_markets; print('import ok')"` — no import errors
- `grep -n "max_pages=50" scout/pipeline.py` — confirms pagination fix
- `grep -n "filter breakdown" scout/pipeline.py` — confirms summary log exists
- `python -m pytest tests/test_pipeline_v2.py -x -q` — existing pipeline tests still pass
</verification>

<success_criteria>
- scan_markets passes `max_pages=50` to fetch_active_markets, removing the 500-market cap
- Every scan run logs a single INFO line: "scan_markets: filter breakdown — fetched=N, passed=M, rejected=K (category=A, liquidity=B, probability_band=C, time_horizon=D)"
- Existing pipeline tests pass with no changes required
</success_criteria>

<output>
After completion, create `.planning/quick/3-investigate-scan-pagination-and-add-filt/3-SUMMARY.md`
</output>
