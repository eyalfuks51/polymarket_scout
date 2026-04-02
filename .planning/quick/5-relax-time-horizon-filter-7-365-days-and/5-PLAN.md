---
phase: quick-5
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - scout/filters.py
  - scout/pipeline.py
  - tests/test_filters.py
autonomous: true
requirements: [QUICK-5]
must_haves:
  truths:
    - "Markets with 91-365 day horizons pass the time_horizon filter"
    - "Markets fetched via scan_markets retain category from events endpoint"
    - "Filter breakdown log shows reduced time_horizon rejections"
  artifacts:
    - path: "scout/filters.py"
      provides: "max_days_to_resolution=365"
      contains: "max_days_to_resolution: int = 365"
    - path: "scout/pipeline.py"
      provides: "Category passthrough from gamma market to MarketData"
    - path: "tests/test_filters.py"
      provides: "Updated default assertion for max_days"
  key_links:
    - from: "scout/pipeline.py"
      to: "MarketData.category"
      via: "Override category from gm.category after fetch_market_data"
      pattern: "market\\.category.*=.*gm\\.category"
---

<objective>
Two targeted fixes to the v2.0 structural filter pipeline:
1. Relax time_horizon max from 90 to 365 days (politics markets resolve 6-18 months out)
2. Fix category=None on markets in scan path: fetch_market_data re-fetches via /markets (no tags), losing the category already extracted from /events. Pass category through from the gamma market.

Purpose: Unblock politics markets that resolve >90 days out. Eliminate false category=None rejections in scan.
Output: Updated filters, pipeline, tests. Verified with `scout scan --phase1-only --dry-run`.
</objective>

<execution_context>
@C:/Users/Eyal/.claude/get-shit-done/workflows/execute-plan.md
@C:/Users/Eyal/.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@scout/filters.py
@scout/pipeline.py
@scout/market_data.py
@scout/clients/gamma.py
@scout/models.py
@tests/test_filters.py
</context>

<tasks>

<task type="auto">
  <name>Task 1: Relax time_horizon max to 365 days and fix category passthrough in scan</name>
  <files>scout/filters.py, scout/pipeline.py, tests/test_filters.py</files>
  <action>
**Fix 1 — Time horizon (scout/filters.py):**
- Change `max_days_to_resolution: int = 90` to `max_days_to_resolution: int = 365` in FilterConfig (line 44).
- Update the module docstring line 6 from "Resolution window: 7-90 days" to "Resolution window: 7-365 days".

**Fix 1 — Test (tests/test_filters.py):**
- Update `test_max_days_default` assertion from `== 90` to `== 365` (line 80).
- Check for any test that creates a market with days > 90 expecting rejection — update those to use days > 365 instead.

**Fix 2 — Category passthrough (scout/pipeline.py):**
The scan_markets loop fetches gamma markets via /events (which has category from tags), then re-fetches each market individually via `fetch_market_data(condition_id)` which uses `/markets` (no tags = category lost).

In the scan_markets loop, after `market = await fetch_market_data(condition_id)` (around line 240), add:
```python
# Preserve category from events endpoint — fetch_market_data re-fetches
# via /markets which has no tag data, losing the category extracted
# from /events by fetch_active_markets_via_events().
if market.category is None and gm.category is not None:
    market.category = gm.category
```

**Fix 2 — Diagnostic logging (scout/pipeline.py):**
After the category passthrough, add a debug log for markets that STILL have category=None after the passthrough:
```python
if market.category is None:
    logger.warning(
        "scan_markets: market %s (%s) has category=None even after events passthrough",
        condition_id, market.question[:60],
    )
```

Also, before the main loop starts, log 5 examples of gamma markets that have category=None from the events fetch itself to understand the source:
```python
_none_cat_examples = [gm for gm in gamma_markets if gm.category is None][:5]
if _none_cat_examples:
    logger.warning(
        "scan_markets: %d markets have category=None from events endpoint. Examples: %s",
        sum(1 for gm in gamma_markets if gm.category is None),
        [(gm.condition_id, gm.question[:50]) for gm in _none_cat_examples],
    )
```
  </action>
  <verify>
    <automated>cd C:/dev/github/personal/polymarket_scout && python -m pytest tests/test_filters.py -x -q 2>&1 | tail -5</automated>
  </verify>
  <done>
- FilterConfig.max_days_to_resolution defaults to 365
- test_max_days_default passes with 365
- scan_markets passes category from gm (events) to market (re-fetched via /markets)
- Diagnostic logging for remaining category=None markets
  </done>
</task>

<task type="auto">
  <name>Task 2: Run scan and verify filter breakdown + passing markets</name>
  <files></files>
  <action>
Run the scan command and capture output:
```bash
cd C:/dev/github/personal/polymarket_scout
python -m scout scan --phase1-only --dry-run 2>&1 | head -100
```

Check the log output for:
1. Filter breakdown line — time_horizon rejections should be dramatically lower than before
2. Category=None diagnostic — how many markets still have None category from events endpoint
3. First 10 markets that PASS all structural filters — print their question, category, days_to_resolution

If the scan CLI doesn't have `--dry-run` or `--phase1-only` flags, check the CLI interface and use the correct flags. The goal is to run phase 1 only (structural filters, no LLM calls) and see which markets pass.

Present the results clearly to the user.
  </action>
  <verify>
    <automated>cd C:/dev/github/personal/polymarket_scout && python -m scout scan --phase1-only --dry-run 2>&1 | grep -E "filter|PASS|category=None|Filter breakdown" | head -20</automated>
  </verify>
  <done>
- Scan completes without errors
- Filter breakdown logged showing reduced time_horizon rejections
- First 10 passing markets displayed with category and days_to_resolution
- Any remaining category=None sources identified via diagnostic log
  </done>
</task>

</tasks>

<verification>
- `python -m pytest tests/test_filters.py -x -q` passes
- `python -m scout scan --phase1-only --dry-run` runs and shows filter breakdown
- time_horizon rejections visibly lower than before (was killing most politics markets)
- Passing markets include politics markets with 90-365 day horizons
</verification>

<success_criteria>
- FilterConfig.max_days_to_resolution == 365
- Category passthrough from events endpoint prevents false None rejections in scan
- Scan output shows filter breakdown and first 10 passing markets
</success_criteria>

<output>
After completion, create `.planning/quick/5-relax-time-horizon-filter-7-365-days-and/5-SUMMARY.md`
</output>
