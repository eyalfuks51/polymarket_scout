---
phase: quick-6
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - scout/filters.py
  - tests/test_filters.py
autonomous: true
requirements: [QUICK-6]
must_haves:
  truths:
    - "FilterConfig().min_liquidity == 10_000.0"
    - "Markets with $10K+ liquidity pass the liquidity filter"
    - "All existing tests pass with updated assertions"
    - "scout scan --phase1-only --dry-run runs and shows filter breakdown"
  artifacts:
    - path: "scout/filters.py"
      provides: "min_liquidity default lowered to 10_000.0"
      contains: "min_liquidity: float = 10_000.0"
    - path: "tests/test_filters.py"
      provides: "Updated test assertions for 10K threshold"
  key_links: []
---

<objective>
Lower the min_liquidity structural filter from $50K to $10K and verify more markets pass.

Purpose: The $50K liquidity floor is too aggressive and filters out viable politics markets. Lowering to $10K expands the eligible universe.
Output: Updated filter default, passing tests, scan output showing expanded market set.
</objective>

<execution_context>
@C:/Users/Eyal/.claude/get-shit-done/workflows/execute-plan.md
@C:/Users/Eyal/.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@scout/filters.py
@tests/test_filters.py
</context>

<tasks>

<task type="auto">
  <name>Task 1: Lower min_liquidity to 10K and update tests</name>
  <files>scout/filters.py, tests/test_filters.py</files>
  <action>
1. In scout/filters.py line 42, change:
   `min_liquidity: float = 50_000.0` -> `min_liquidity: float = 10_000.0`

2. Update the module docstring (line 5) to reflect "$10,000" instead of "$50,000".

3. In tests/test_filters.py, update these tests:

   a. test_min_liquidity_default (line 70-72):
      Change `assert config.min_liquidity == 50_000.0` -> `assert config.min_liquidity == 10_000.0`

   b. test_low_liquidity_rejected (line 167-172):
      Change liquidity from 10_000.0 to something below 10K, e.g. 5_000.0.
      Update the assertion string match from "10,000"/"10000" to "5,000"/"5000".

   c. test_liquidity_at_minimum_passes (line 174-179):
      Change liquidity from 50_000.0 to 10_000.0.
      Update assertion string match from "50,000"/"50000" to "10,000"/"10000".

   d. test_rejection_reason_includes_minimum (line 181-187):
      Change liquidity from 10_000.0 to 5_000.0 (so it actually gets rejected).
      Change assertion from `"50,000" in liq_reason` to `"10,000" in liq_reason`.

4. Run `py -m pytest tests/test_filters.py -x -q` to confirm all tests pass.
  </action>
  <verify>
    <automated>cd C:/dev/github/personal/polymarket_scout && py -m pytest tests/test_filters.py -x -q</automated>
  </verify>
  <done>min_liquidity default is 10_000.0, all test_filters.py tests pass with updated assertions</done>
</task>

<task type="auto">
  <name>Task 2: Run scan and capture filter breakdown + first 10 passing markets</name>
  <files></files>
  <action>
1. Run: `py -m scout scan --phase1-only --dry-run 2>&1 | head -100`
2. Capture the filter breakdown (rejection counts per filter) and the first 10 markets that pass structural filters.
3. Include this output in the SUMMARY so we can see the impact of lowering liquidity from 50K to 10K.

Note: This is a read-only scan (--dry-run). No trades or notifications will fire.
  </action>
  <verify>
    <automated>cd C:/dev/github/personal/polymarket_scout && py -m scout scan --phase1-only --dry-run 2>&1 | head -5</automated>
  </verify>
  <done>Scan completes without error, filter breakdown captured showing expanded market count vs previous 50K threshold</done>
</task>

</tasks>

<verification>
- `py -m pytest tests/test_filters.py -x -q` — all pass
- `py -m scout scan --phase1-only --dry-run` — runs without error, shows more markets passing liquidity filter
</verification>

<success_criteria>
- FilterConfig default min_liquidity is 10_000.0
- All tests pass
- Scan output shows filter breakdown with markets passing at the new 10K threshold
</success_criteria>

<output>
After completion, create `.planning/quick/6-lower-min-liquidity-from-50k-to-10k-and-/6-SUMMARY.md`
</output>
