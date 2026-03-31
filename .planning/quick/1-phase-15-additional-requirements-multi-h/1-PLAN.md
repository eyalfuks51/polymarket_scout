---
phase: 15-historical-base-rates-v2
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - scout/base_rates.py
  - tests/test_base_rates.py
  - scout/fair_value.py
autonomous: true
requirements: [CAL-01, CAL-02]
must_haves:
  truths:
    - "Resolved markets table stores price_at_7d, price_at_14d, price_at_30d, price_at_60d columns alongside last_traded_price"
    - "get_base_rate accepts a horizon parameter (7, 14, 30, 60) and returns horizon-specific calibration data"
    - "compute_base_rate_table accepts a horizon parameter and builds buckets from the corresponding horizon price column"
    - "CLI `scout base-rates show` displays calibration tables for all four horizons"
    - "collect_resolved_markets populates horizon prices from available data sources (Polymarket API or poly_data dataset)"
    - "Weekly refresh skips markets already in DB (existing INSERT OR IGNORE behavior preserved)"
  artifacts:
    - path: "scout/base_rates.py"
      provides: "Multi-horizon base rate collection, storage, and calibration"
      contains: "price_at_7d"
    - path: "tests/test_base_rates.py"
      provides: "Tests for multi-horizon storage and calibration lookup"
      contains: "horizon"
    - path: "scout/fair_value.py"
      provides: "Fair value engine consuming horizon-aware base rates"
      contains: "horizon"
  key_links:
    - from: "scout/base_rates.py"
      to: "scout/fair_value.py"
      via: "get_base_rate(price, horizon=14)"
      pattern: "get_base_rate.*horizon"
---

<objective>
Enhance the Phase 15 base rates module to capture market prices at MULTIPLE time horizons (7d, 14d, 30d, 60d before resolution) instead of only the last traded price. Build separate calibration curves per horizon so downstream fair value can say "markets priced 60-70% at 14 days before close resolved YES 61.3% of the time."

Purpose: Single-point `lastTradePrice` is a weak calibration signal (only 18 of 9,026 markets fell in the 10-90% range). Multi-horizon data from historical price series dramatically increases useful calibration samples and enables time-aware base rates.

Output: Updated `scout/base_rates.py` with multi-horizon DB schema, collection from best available data source, horizon-aware calibration functions, and updated `scout/fair_value.py` integration.
</objective>

<execution_context>
@C:/Users/Eyal/.claude/get-shit-done/workflows/execute-plan.md
@C:/Users/Eyal/.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@.planning/PROJECT.md
@.planning/ROADMAP.md
@.planning/STATE.md
@.planning/phases/15-historical-base-rates/15-01-SUMMARY.md

<interfaces>
<!-- Current base_rates.py API that must be extended (not broken) -->

From scout/base_rates.py:
```python
@dataclass
class ResolvedMarket:
    condition_id: str
    question: str
    final_resolution: str  # "YES" or "NO"
    last_traded_price: float
    category: str
    end_date: str
    collected_at: str

@dataclass
class BaseBucket:
    lower: int
    upper: int
    label: str
    count: int
    yes_count: int
    yes_rate: float | None

def get_base_rate(price: float, db_path=None, conn=None) -> tuple[float | None, int]:
    """Returns (yes_rate, sample_count) for the given price bucket."""

def compute_base_rate_table(db_path=None, conn=None) -> list[BaseBucket]:
    """Returns 8 BaseBucket objects (10-20% through 80-90%)."""

async def collect_resolved_markets(db_path=None, max_pages=50, conn=None) -> int:
    """Fetches resolved markets, stores with INSERT OR IGNORE. Returns insert count."""
```

From scout/fair_value.py:
```python
@dataclass
class FairValueResult:
    fair_value: float
    base_rate: float
    llm_adjustment: float
    edge: float
    edge_sufficient: bool
    confidence_note: str

def compute_fair_value(market_price: float, llm_adjustment: float | None = None,
                       db_path=None, conn=None) -> FairValueResult:
```

DB schema (current):
```sql
CREATE TABLE resolved_markets (
    condition_id TEXT PRIMARY KEY,
    question TEXT NOT NULL,
    final_resolution TEXT NOT NULL,
    last_traded_price REAL NOT NULL,
    category TEXT NOT NULL,
    end_date TEXT,
    collected_at TEXT NOT NULL
)
```
</interfaces>
</context>

<tasks>

<task type="auto">
  <name>Task 1: Research data sources and add multi-horizon DB schema + collection</name>
  <files>scout/base_rates.py, tests/test_base_rates.py</files>
  <action>
**Step 1: Research available data sources (5 min max)**

Check these two sources for historical price-at-time data:

1. `pip install polymarket-apis` — check if this PyPI package exists and provides historical price series (price at specific timestamps). Run `pip install polymarket-apis` and inspect the module. If it wraps Gamma/CLOB and provides time-series price data, use it.

2. Check `https://github.com/warproxxx/poly_data` — look at the README and data format. If it provides a downloadable dataset of resolved markets WITH historical price snapshots at various dates, this could be the richest source.

3. Check Polymarket CLOB API for historical price/candle endpoints — e.g. `GET /prices-history` or similar timeseries endpoint that accepts a condition_id and returns historical prices.

**Decision tree:**
- If `poly_data` has a downloadable CSV/parquet with price history per market per date: USE IT as primary source for backfill, Polymarket API for ongoing refresh.
- If `polymarket-apis` provides a clean `get_price_history(condition_id, timestamp)` method: USE IT.
- If Polymarket CLOB has a timeseries endpoint: USE IT with batch fetching.
- If NONE provide historical prices at arbitrary timestamps: Store NULL for horizon prices on backfill, and for NEW markets going forward, schedule periodic snapshots (different architecture — document this finding and implement a `market_snapshots` table that captures current prices of open markets on each weekly run, so when they eventually resolve we have horizon data).

**Step 2: Extend DB schema**

Add columns to `resolved_markets` table via migration (ALTER TABLE, not recreate):

```sql
ALTER TABLE resolved_markets ADD COLUMN price_at_7d REAL;
ALTER TABLE resolved_markets ADD COLUMN price_at_14d REAL;
ALTER TABLE resolved_markets ADD COLUMN price_at_30d REAL;
ALTER TABLE resolved_markets ADD COLUMN price_at_60d REAL;
```

Add migration logic in `_get_db()` — check if columns exist, add if missing (idempotent). Use `PRAGMA table_info(resolved_markets)` to detect existing columns.

**Step 3: Update collection to populate horizon prices**

Based on research findings:
- If historical price API exists: For each resolved market, fetch price at `end_date - 7d`, `end_date - 14d`, `end_date - 30d`, `end_date - 60d`. Rate-limit to avoid API throttling (0.2s between calls).
- If using poly_data dataset: Parse the dataset, match by condition_id, extract prices at the four horizons.
- If no historical data available: Leave horizon columns NULL for existing markets. Add a `market_snapshots` table (condition_id, snapshot_date, yes_price) for forward-looking collection of open markets.

Update `collect_resolved_markets` to:
- Continue using INSERT OR IGNORE for new markets (idempotent weekly refresh preserved)
- When horizon prices are available, UPDATE existing rows that have NULL horizon columns (backfill mode)
- Add a `--backfill-prices` CLI flag that specifically fetches historical prices for markets already in DB but missing horizon data

**Step 4: Update tests**

Add tests for:
- DB migration adds new columns without losing existing data
- Horizon price storage and retrieval
- NULL handling for markets without horizon data
- Backfill updates existing rows with horizon prices

Keep all existing tests passing — this is additive, not destructive.
  </action>
  <verify>
    <automated>cd C:/dev/github/personal/polymarket_scout && python -m pytest tests/test_base_rates.py -x -q 2>&1 | tail -5</automated>
  </verify>
  <done>
- resolved_markets table has price_at_7d, price_at_14d, price_at_30d, price_at_60d columns
- Migration is idempotent (running _get_db twice doesn't error)
- Collection populates horizon prices from best available source (or documents why NULLs)
- All existing tests still pass, new horizon tests pass
  </done>
</task>

<task type="auto">
  <name>Task 2: Multi-horizon calibration functions and fair_value integration</name>
  <files>scout/base_rates.py, scout/fair_value.py, tests/test_base_rates.py</files>
  <action>
**Step 1: Add horizon parameter to calibration functions**

Update `compute_base_rate_table` signature:
```python
def compute_base_rate_table(
    db_path=None, conn=None, horizon: int | None = None
) -> list[BaseBucket]:
```

- `horizon=None` (default): uses `last_traded_price` column (backwards compatible)
- `horizon=7`: uses `price_at_7d` column
- `horizon=14`: uses `price_at_14d` column
- `horizon=30`: uses `price_at_30d` column
- `horizon=60`: uses `price_at_60d` column

The SQL query selects from the appropriate column. Skip rows where the horizon column is NULL.

Update `get_base_rate` signature:
```python
def get_base_rate(
    price: float, db_path=None, conn=None, horizon: int | None = None
) -> tuple[float | None, int]:
```

Passes `horizon` through to `compute_base_rate_table`.

**Step 2: Update CLI `show` command**

Update `scout base-rates show` to display all horizons:
- Add `--horizon` option accepting 7, 14, 30, 60, or "all" (default: "all")
- When "all": display a table per horizon (4 tables), plus the original lastTradePrice table
- Each table titled: "Calibration at 7 days before resolution", etc.
- Show total sample count per horizon table so user can see data coverage

**Step 3: Update fair_value.py**

Update `compute_fair_value` to accept optional `horizon` parameter:
```python
def compute_fair_value(
    market_price: float,
    llm_adjustment: float | None = None,
    db_path=None, conn=None,
    horizon: int | None = None,
) -> FairValueResult:
```

Pass `horizon` to `get_base_rate`. Update `confidence_note` to include which horizon was used:
- "Base rate from 47 historical markets in 60-70% bucket at 14 days before resolution (yes_rate=61.3%)"

Default horizon=None preserves full backwards compatibility.

**Step 4: Add tests**

- Test `compute_base_rate_table(horizon=14)` uses price_at_14d column
- Test `get_base_rate(0.65, horizon=30)` returns correct bucket from 30d prices
- Test horizon=None still uses last_traded_price (backwards compat)
- Test `compute_fair_value(0.65, horizon=14)` confidence_note mentions horizon
- Test rows with NULL horizon price are excluded from horizon-specific calibration
  </action>
  <verify>
    <automated>cd C:/dev/github/personal/polymarket_scout && python -m pytest tests/test_base_rates.py tests/test_fair_value.py -x -q 2>&1 | tail -5</automated>
  </verify>
  <done>
- get_base_rate and compute_base_rate_table accept horizon parameter (7, 14, 30, 60)
- horizon=None is backwards compatible with existing behavior
- CLI `show` displays multi-horizon calibration tables
- compute_fair_value passes horizon through and updates confidence_note
- All tests pass including new horizon-specific tests
  </done>
</task>

</tasks>

<verification>
1. `python -m pytest tests/test_base_rates.py tests/test_fair_value.py -x -q` -- all tests pass
2. `python -c "from scout.base_rates import _get_db; c=_get_db(':memory:'); print([r[1] for r in c.execute('PRAGMA table_info(resolved_markets)').fetchall()])"` -- shows price_at_7d, price_at_14d, price_at_30d, price_at_60d columns
3. `python -m scout.base_rates show --horizon all` -- displays calibration tables per horizon (may show empty if no historical price data available yet)
4. `python -c "from scout.fair_value import compute_fair_value; r = compute_fair_value(0.65, horizon=14); print(r.confidence_note)"` -- mentions horizon in confidence note
</verification>

<success_criteria>
- DB schema extended with 4 horizon price columns (idempotent migration)
- Calibration functions support per-horizon queries while preserving backwards compatibility
- Fair value engine can consume horizon-specific base rates
- Data source research documented in code comments (what works, what doesn't)
- Weekly refresh (INSERT OR IGNORE) behavior preserved
- If historical price data is unavailable from any source, a forward-looking snapshot strategy is implemented and documented
</success_criteria>

<output>
After completion, create `.planning/quick/1-phase-15-additional-requirements-multi-h/1-SUMMARY.md`
</output>
