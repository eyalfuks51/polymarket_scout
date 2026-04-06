---
phase: quick-10
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - scout/clients/clob.py
  - scout/market_data.py
  - scout/filters.py
  - scout/paper_trader.py
  - tests/test_filters.py
  - tests/test_paper_trader.py
autonomous: true
requirements: [QUICK-10, QUICK-11]

must_haves:
  truths:
    - "Markets with spread > 8% are rejected with a spread rejection reason"
    - "Markets with spread <= 8% pass the spread filter"
    - "Opening a 21st paper trade when 20 are open is skipped with a warning"
    - "Opening a trade when 19 are open succeeds"
    - "Resolved trades do not count toward the open position cap"
  artifacts:
    - path: "scout/clients/clob.py"
      provides: "ClobClient.get_spread() method"
      exports: ["get_spread"]
    - path: "scout/market_data.py"
      provides: "MarketData.spread field + fetch_market_data populates it"
      contains: "spread"
    - path: "scout/filters.py"
      provides: "Spread check in run_structural_filters + MAX_SPREAD constant"
      contains: "MAX_SPREAD"
    - path: "scout/paper_trader.py"
      provides: "Max open positions guard in log_buy_signal"
      contains: "MAX_OPEN_POSITIONS"
  key_links:
    - from: "scout/market_data.py"
      to: "scout/clients/clob.py"
      via: "clob.get_spread(yes_token_id)"
      pattern: "get_spread"
    - from: "scout/filters.py"
      to: "market.spread"
      via: "spread filter check"
      pattern: "market\\.spread"
    - from: "scout/paper_trader.py"
      to: "PaperTradeLogRow"
      via: "count open trades before insert"
      pattern: "MAX_OPEN_POSITIONS"
---

<objective>
Add a spread filter to the v2.0 pipeline and a max open positions cap to the paper trader.

Purpose: Wide bid/ask spreads make edge uncapturable, producing misleading P&L. Unlimited concurrent paper trades create unrealistic concentration risk.
Output: MarketData gains a spread field; filters.py rejects wide-spread markets; paper_trader.py caps concurrent open trades at 20.
</objective>

<execution_context>
@C:/Users/Eyal/.claude/get-shit-done/workflows/execute-plan.md
@C:/Users/Eyal/.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@.planning/PROJECT.md
@.planning/ROADMAP.md
@.planning/STATE.md

@scout/clients/clob.py
@scout/market_data.py
@scout/filters.py
@scout/paper_trader.py
@tests/test_filters.py
@tests/test_paper_trader.py

<interfaces>
<!-- Key contracts the executor needs. -->

From scout/clients/clob.py — existing methods:
```python
async def get_midpoint(self, token_id: str) -> float: ...
async def get_prices(self, token_id: str) -> TokenPrice: ...
```
The comment says "Never calls /book endpoint — it returns stale data (DATA-04)."
The CLOB API has a /spread endpoint: GET /spread?token_id={token_id} -> {"spread": "0.05"}

From scout/market_data.py — MarketData dataclass:
```python
@dataclass
class MarketData:
    condition_id: str
    question: str
    description: str
    category: str | None
    market_price: float      # YES token midpoint from CLOB
    volume_24h: float
    liquidity: float
    end_date: datetime | None
    resolution_criteria: str
    tokens: list[dict]
    # NEW: spread: float | None = None  <-- to be added
```

fetch_market_data() already calls clob.get_midpoint(yes_token_id).
A new clob.get_spread(yes_token_id) call should be added right after,
with a try/except fallback to None if the endpoint fails.

From scout/filters.py — existing pattern:
```python
MAX_SPREAD: float = 0.08  # Add this constant near MIN_LIQUIDITY, MIN_EDGE equivalents

@dataclass
class FilterConfig:
    min_price: float = 0.10
    max_price: float = 0.90
    min_liquidity: float = 10_000.0
    min_days_to_resolution: int = 7
    max_days_to_resolution: int = 365
    allowed_categories: list[str] = ...
    min_description_length: int = 50
    max_spread: float = 0.08  # Add this field
```

From scout/paper_trader.py — existing constants:
```python
BANKROLL: float = 1000.0
MAX_POSITION_PCT: float = 0.05
# Add: MAX_OPEN_POSITIONS: int = 20
```

From tests/test_paper_trader.py — uses in-memory SQLite:
```python
@pytest.fixture()
def engine():
    eng = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(eng)
    return eng
```

From scout/db/models.py:
```python
class PaperTradeLogRow(Base):
    resolved_at: Mapped[datetime | None]  # None = unresolved/open
```
</interfaces>
</context>

<tasks>

<task type="auto" tdd="true">
  <name>Task 1: Add spread to ClobClient, MarketData, and filters</name>
  <files>scout/clients/clob.py, scout/market_data.py, scout/filters.py, tests/test_filters.py</files>
  <behavior>
    - test_spread_filter_pass: market with spread=0.03 (below MAX_SPREAD=0.08) passes filter
    - test_spread_filter_fail: market with spread=0.12 (above MAX_SPREAD=0.08) is rejected with reason containing "Spread too wide: 12.0% > 8.0%"
    - test_spread_filter_none: market with spread=None (CLOB call failed) passes filter (non-blocking — skip if unknown)
    - test_spread_reason_in_rejection: FilterResult.rejection_reasons contains the spread message when rejected
    - test_filter_config_max_spread_default: FilterConfig().max_spread == 0.08
  </behavior>
  <action>
    1. In scout/clients/clob.py — add get_spread() method after get_prices():
       ```python
       @with_retry()
       async def get_spread(self, token_id: str) -> float:
           """Fetch the bid/ask spread for a token.
           Returns spread as a float (e.g. 0.05 = 5 cents).
           """
           logger.info("Fetching spread for token %s", token_id)
           response = await self._http.get(
               "/spread",
               params={"token_id": token_id},
           )
           response.raise_for_status()
           data = response.json()
           spread = float(data["spread"])
           logger.info("Spread for %s: %.4f", token_id, spread)
           return spread
       ```

    2. In scout/market_data.py — add spread field to MarketData dataclass:
       ```python
       spread: float | None = None   # bid/ask spread from CLOB, None if unavailable
       ```
       In fetch_market_data(), after the get_midpoint() call, fetch spread with a non-fatal try/except:
       ```python
       spread: float | None = None
       if yes_token_id:
           try:
               spread = await clob.get_spread(yes_token_id)
           except Exception:
               logger.warning("Could not fetch spread for %s — skipping spread filter", condition_id)
       ```
       Pass spread=spread to the MarketData constructor.

    3. In scout/filters.py — add MAX_SPREAD constant and FilterConfig field, then add spread check as filter #5 (before ambiguity):
       ```python
       MAX_SPREAD: float = 0.08  # Maximum acceptable bid/ask spread (8 cents)
       ```
       Add to FilterConfig:
       ```python
       max_spread: float = 0.08
       ```
       Add filter check in run_structural_filters() after the category check:
       ```python
       # 5. Spread check (skip if spread is None — data unavailable)
       if market.spread is not None and market.spread > config.max_spread:
           rejection_reasons.append(
               f"Spread too wide: {market.spread:.1%} > {config.max_spread:.1%}"
           )
           logger.debug(
               "Spread filter FAIL: %.4f > %.4f",
               market.spread,
               config.max_spread,
           )
       ```
       Renumber the existing ambiguity check to #6 (just update the comment number).

    4. In tests/test_filters.py — add spread to _make_market() helper with default=None, then add the 5 test cases from the behavior block. The _make_market helper should accept spread= kwarg and set it on the returned MarketData.
  </action>
  <verify>
    <automated>python -m pytest tests/test_filters.py -x -q 2>&1 | tail -20</automated>
  </verify>
  <done>All existing filter tests pass, 5 new spread tests pass. spread=None markets pass the filter (non-blocking). spread=0.12 markets are rejected with the formatted reason string.</done>
</task>

<task type="auto" tdd="true">
  <name>Task 2: Add MAX_OPEN_POSITIONS cap to paper_trader</name>
  <files>scout/paper_trader.py, tests/test_paper_trader.py</files>
  <behavior>
    - test_open_positions_under_cap: with 19 open trades, log_buy_signal succeeds and returns a PaperTradeLogRow
    - test_open_positions_at_cap: with 20 open trades (resolved_at IS NULL), log_buy_signal returns None and logs a warning
    - test_resolved_trades_dont_count: 25 total trades but all resolved (resolved_at IS NOT NULL) — new trade is logged (open count = 0)
    - test_max_open_positions_constant: MAX_OPEN_POSITIONS == 20
  </behavior>
  <action>
    1. In scout/paper_trader.py — add constant after MAX_POSITION_PCT:
       ```python
       MAX_OPEN_POSITIONS: int = 20  # Maximum concurrent open paper trades
       ```

    2. Change log_buy_signal return type to PaperTradeLogRow | None (update signature and docstring).

    3. Add open count check at the START of log_buy_signal, after validation of fv/debate but before the row creation:
       ```python
       # Cap open positions
       open_count = (
           session.query(PaperTradeLogRow)
           .filter(PaperTradeLogRow.resolved_at.is_(None))
           .count()
       )
       if open_count >= MAX_OPEN_POSITIONS:
           logger.warning(
               "Max open positions (%d) reached, skipping trade for %s",
               MAX_OPEN_POSITIONS,
               market.condition_id,
           )
           return None
       ```

    4. In tests/test_paper_trader.py — add the 4 test cases. Use a helper that inserts N open PaperTradeLogRow rows directly into the session. For resolved trades, set resolved_at to a datetime. Import MAX_OPEN_POSITIONS from scout.paper_trader.

    5. Update the callers of log_buy_signal (scout/pipeline.py and scout/bridge.py) to handle None return — both already use try/except non-fatal pattern. Check if they assign the return value; if so, guard with `if row is not None`.
  </action>
  <verify>
    <automated>python -m pytest tests/test_paper_trader.py -x -q 2>&1 | tail -20</automated>
  </verify>
  <done>All existing paper trader tests pass. 4 new tests pass. At cap=20, trade is skipped with warning and None is returned. Resolved trades do not count. Callers of log_buy_signal handle None without crashing.</done>
</task>

</tasks>

<verification>
Run full test suite to confirm no regressions:

```
python -m pytest tests/test_filters.py tests/test_paper_trader.py tests/test_pipeline_v2.py -q 2>&1 | tail -30
```

Confirm:
- All spread filter tests pass (tight spread passes, wide spread rejected, None spread passes)
- All paper trader tests pass (under cap logs trade, at cap skips with None, resolved don't count)
- Pipeline v2 tests show no regressions from the MarketData spread field addition
</verification>

<success_criteria>
- MAX_SPREAD = 0.08 in filters.py, max_spread field in FilterConfig
- spread: float | None = None field in MarketData dataclass
- ClobClient.get_spread() method exists, called in fetch_market_data with try/except
- Markets with spread > 0.08 rejected with "Spread too wide: X% > 8.0%" reason
- Markets with spread = None pass (data unavailable treated as non-blocking)
- MAX_OPEN_POSITIONS = 20 in paper_trader.py
- log_buy_signal returns None (not raises) when open count >= MAX_OPEN_POSITIONS
- log_buy_signal counts only unresolved trades (resolved_at IS NULL)
- All new tests pass, no existing test regressions
</success_criteria>

<output>
After completion, create `.planning/quick/10-spread-filter-and-max-open-positions-cap/10-SUMMARY.md`
</output>
