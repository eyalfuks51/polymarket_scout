---
phase: quick
plan: 2
type: execute
wave: 1
depends_on: []
files_modified:
  - scout/base_rates.py
  - tests/test_base_rates.py
autonomous: true
requirements: [quick-2]
must_haves:
  truths:
    - "Calibration table shows non-zero YES rates across populated buckets"
    - "last_traded_price column contains pre-settlement prices (not 1.0 or 0.0 settlement values)"
    - "Thousands of politics markets are collected (not just 18)"
    - "Both YES and NO resolutions appear in calibration buckets"
  artifacts:
    - path: "scout/base_rates.py"
      provides: "Fixed base rates collection with proper pre-settlement price extraction"
    - path: "tests/test_base_rates.py"
      provides: "Tests covering the fixed price extraction logic"
  key_links:
    - from: "scout/base_rates.py"
      to: "CLOB /prices-history API"
      via: "_fetch_horizon_price for 1-day-before price"
      pattern: "price_at_1d|_fetch_pre_settlement_price"
---

<objective>
Fix base rates calibration data quality: the `last_traded_price` column stores settlement prices (1.0 / 0.0) instead of pre-settlement prices, making the calibration table useless (all prices fall outside 10-90% range, so every bucket is empty or shows 0% YES rate).

Purpose: Without accurate pre-settlement prices, the calibration system cannot compute meaningful base rates, which are the foundation of the fair value engine.

Output: Fixed collection logic that stores actual pre-settlement prices, plus backfill of existing DB rows. Calibration table displays non-trivial YES rates across populated buckets.
</objective>

<execution_context>
@C:/Users/Eyal/.claude/get-shit-done/workflows/execute-plan.md
@C:/Users/Eyal/.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@scout/base_rates.py
@tests/test_base_rates.py

<diagnosis>
## Root Cause Analysis (pre-investigated)

**Issue 1: last_traded_price stores settlement prices, not pre-settlement prices**

DB query shows 8455 of 9026 rows have last_traded_price = 1.0. The Gamma API's `lastTradePrice`
field on closed/settled markets returns the final trade price, which is at or near the settlement
value (1.0 for YES winners, ~0 for NO winners) because traders buy at 0.99+ once the outcome is
obvious. This is NOT the "price before the market resolved" that calibration needs.

Evidence:
```
(1.0, 8455)    -- 93.7% of all rows
(0.001, 370)   -- settlement-adjacent prices
```

Since ALL prices are near 0.0 or 1.0, they fall outside the 10-90% calibration range, making
every bucket empty and showing 0% YES rate.

**Issue 2: Pagination is actually working fine**

We have 9026 rows in the DB, not 18. The user's earlier observation of 18 was likely from
an initial test run with max_pages=1. Pagination is confirmed working.

**Issue 3: YES/NO resolution parsing is correct**

Resolution distribution shows YES=2588, NO=6438 -- the outcome parsing via `_determine_resolution`
(checking outcomePrices[0] >= 0.99 for YES, <= 0.01 for NO) is working correctly. The 0% YES rate
in the calibration TABLE is because no prices fall in any 10-90% bucket, not because resolutions
are wrong.

## Fix Strategy

The existing horizon price infrastructure (`_fetch_horizon_price`) fetches prices from the CLOB
`/prices-history` endpoint at 7d, 14d, 30d, 60d before resolution. We need to also fetch a
**1-day-before price** (price_at_1d) and use THAT as the primary `last_traded_price` for calibration.

Alternatively, we can compute a corrected `last_traded_price` by using price_at_7d as a fallback
proxy. But the cleanest fix is:

1. Add a `price_at_1d` column to capture the YES price ~24h before settlement
2. During collection, fetch price_at_1d from CLOB API (same as other horizons)
3. Update `compute_base_rate_table` default (horizon=None) to use `price_at_1d` instead of
   `last_traded_price` when available, falling back to `last_traded_price` for pre-CLOB markets
4. Add `1` to `_VALID_HORIZONS` and `_HORIZON_COLUMN`
5. Backfill existing 9026 rows with price_at_1d from CLOB API
</diagnosis>
</context>

<tasks>

<task type="auto">
  <name>Task 1: Add price_at_1d column and fix pre-settlement price logic</name>
  <files>scout/base_rates.py, tests/test_base_rates.py</files>
  <action>
In scout/base_rates.py:

1. Add `price_at_1d` to the horizon system:
   - Add `1` to `_VALID_HORIZONS`: `frozenset([1, 7, 14, 30, 60])`
   - Add to `_HORIZON_COLUMN`: `{1: "price_at_1d", 7: "price_at_7d", ...}`
   - Add `price_at_1d: float | None = None` field to `ResolvedMarket` dataclass (before price_at_7d)

2. Add idempotent migration for `price_at_1d` column in `_get_db`:
   - Add `("price_at_1d", "REAL")` to the migration list (before price_at_7d entry)

3. Update `_fetch_all_horizon_prices` to include horizon 1:
   - Change `for horizon in (7, 14, 30, 60):` to `for horizon in (1, 7, 14, 30, 60):`

4. Update `collect_resolved_markets` INSERT statement:
   - Add `price_at_1d` to both the column list and VALUES placeholders
   - Add `horizon_prices.get(1)` to the values tuple

5. Fix `compute_base_rate_table` default behavior (horizon=None):
   - When `horizon is None`, use SQL: `COALESCE(price_at_1d, last_traded_price)` as the price column
   - This ensures the calibration table uses the 1-day-before price when available, falling back
     to last_traded_price for markets where CLOB data is unavailable
   - The SQL becomes: `SELECT COALESCE(price_at_1d, last_traded_price), final_resolution FROM resolved_markets`

6. Update `show_cmd` CLI to include "1" in horizon choices:
   - `type=click.Choice(["all", "1", "7", "14", "30", "60"])`
   - Update `horizons_to_show` for "all" to include `[None, 1, 7, 14, 30, 60]`

7. Update `backfill_horizon_prices` SQL query to also check `price_at_1d IS NULL`:
   - Add `price_at_1d` to the SELECT, UPDATE SET, and WHERE clauses
   - The WHERE should include `OR price_at_1d IS NULL`

In tests/test_base_rates.py:

8. Add test `test_horizon_1_uses_price_at_1d_column` in `TestComputeBaseRateTableHorizon`:
   - Insert market with last_traded_price=1.0 (settlement) and price_at_1d=0.65
   - Verify horizon=1 calibration puts it in 60-70% bucket
   - Verify horizon=None also uses price_at_1d (via COALESCE) and puts it in 60-70% bucket

9. Add test `test_default_horizon_prefers_price_at_1d_over_settlement_price`:
   - Insert market with last_traded_price=1.0 and price_at_1d=0.45
   - Call `compute_base_rate_table(conn=conn, horizon=None)`
   - Assert bucket 40-50 has count=1 (not bucket outside range from 1.0)

10. Add test `test_default_horizon_falls_back_to_last_traded_when_1d_null`:
    - Insert market with last_traded_price=0.65 and price_at_1d=None
    - Call `compute_base_rate_table(conn=conn, horizon=None)`
    - Assert bucket 60-70 has count=1

11. Update `_insert_market` helper to accept `price_at_1d` parameter and include it in INSERT.

12. Add `1` to the `_VALID_HORIZONS` test if there's an existing test checking valid horizons.
  </action>
  <verify>
    <automated>cd C:/dev/github/personal/polymarket_scout && py -m pytest tests/test_base_rates.py -x -q 2>&1 | tail -20</automated>
  </verify>
  <done>
    - price_at_1d column added via idempotent migration
    - Collection fetches 1-day-before price from CLOB API alongside other horizons
    - Default calibration (horizon=None) uses COALESCE(price_at_1d, last_traded_price)
    - Tests pass: settlement prices (1.0) correctly bypassed when price_at_1d available
    - Tests pass: fallback to last_traded_price when price_at_1d is NULL
  </done>
</task>

<task type="auto">
  <name>Task 2: Backfill price_at_1d for existing markets and verify calibration</name>
  <files>scout/base_rates.py</files>
  <action>
After Task 1 code changes are in place:

1. Run the backfill command to populate price_at_1d for existing 9026 markets:
   ```
   py -m scout.base_rates collect --backfill-prices
   ```
   This will trigger `backfill_horizon_prices()` which now includes price_at_1d.

   NOTE: This will make ~9000 * 5 = 45000 API calls at 0.2s delay each. That's ~2.5 hours.
   For a quick verification, we can do a targeted backfill of just a subset first.

   Actually, a faster approach: write a small one-off script (or add a CLI flag) to backfill
   ONLY price_at_1d for markets that already have other horizon prices filled (they already
   have clob_token_id). Run:

   Add a `--horizon-only` option to the backfill flow OR just run the backfill which will
   now check for price_at_1d IS NULL and fetch it.

   Since this is a long-running operation, the executor should:
   a. First, do a quick test: backfill just 5 markets to verify the 1d price fetch works:
      ```python
      # Quick test in Python REPL
      import asyncio, httpx
      from scout.base_rates import _fetch_horizon_price, _get_db
      from datetime import datetime, timezone
      conn = _get_db()
      row = conn.execute(
          "SELECT clob_token_id, end_date FROM resolved_markets WHERE clob_token_id IS NOT NULL LIMIT 1"
      ).fetchone()
      if row:
          token_id, end_date_str = row
          end_date = datetime.fromisoformat(end_date_str.replace('Z', '+00:00'))
          if end_date.tzinfo is None:
              end_date = end_date.replace(tzinfo=timezone.utc)
          async def test():
              async with httpx.AsyncClient(timeout=30) as http:
                  price = await _fetch_horizon_price(http, token_id, 1, end_date)
                  print(f"1d price: {price}")
          asyncio.run(test())
      ```

   b. If the 1d price comes back as a float in 0-1 range, the fix is working.
   c. Run the full backfill in background (it will take time):
      `py -m scout.base_rates collect --backfill-prices`
   d. After backfill completes (or enough rows are done), run `py -m scout.base_rates show`
      and verify the calibration table now shows non-zero YES rates in populated buckets.

2. If the CLOB API returns None for the 1-day horizon on many markets (possible for older
   pre-CLOB markets), that's expected -- those will fall back to last_traded_price via COALESCE,
   which will still be 1.0 and excluded from calibration. That's correct behavior -- we simply
   don't have reliable price data for those markets.

3. Verify final state: `py -m scout.base_rates show` should show:
   - Populated buckets with non-zero counts
   - YES rates that are non-zero and roughly track the bucket midpoint (calibration signal)
  </action>
  <verify>
    <automated>cd C:/dev/github/personal/polymarket_scout && py -c "
from scout.base_rates import _get_db
conn = _get_db()
cols = {r[1] for r in conn.execute('PRAGMA table_info(resolved_markets)').fetchall()}
assert 'price_at_1d' in cols, 'price_at_1d column missing'
# Check that at least the migration ran
print('price_at_1d column exists: OK')
# Check calibration table has data in range
from scout.base_rates import compute_base_rate_table
buckets = compute_base_rate_table(conn=conn)
total = sum(b.count for b in buckets)
print(f'Total markets in calibration range: {total}')
# After backfill, we expect some markets in range
conn.close()
"</automated>
  </verify>
  <done>
    - price_at_1d column exists in calibration.db
    - At least a test subset of markets have price_at_1d populated from CLOB API
    - Calibration table shows non-zero market counts in buckets (with available data)
    - `py -m scout.base_rates show` renders a meaningful calibration table
  </done>
</task>

</tasks>

<verification>
1. `py -m pytest tests/test_base_rates.py -x -q` -- all tests pass
2. `py -m scout.base_rates show` -- calibration table shows non-zero YES rates in populated buckets
3. DB query: `SELECT COUNT(*) FROM resolved_markets WHERE price_at_1d IS NOT NULL` returns > 0
</verification>

<success_criteria>
- The calibration table has meaningful data: multiple buckets with non-zero counts and non-zero YES rates
- The fundamental bug (storing settlement prices as pre-settlement prices) is fixed
- Existing tests pass, new tests cover the COALESCE fallback logic
- The price_at_1d horizon is integrated consistently with the existing 7/14/30/60 horizon system
</success_criteria>

<output>
After completion, create `.planning/quick/2-fix-base-rates-calibration-investigate-c/2-SUMMARY.md`
</output>
