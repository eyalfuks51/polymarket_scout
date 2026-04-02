---
phase: quick-7
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - scout/filters.py
  - scout/pipeline.py
  - scout/clients/gamma.py
autonomous: true
requirements: [QUICK-7]

must_haves:
  truths:
    - "Category whitelist covers ~90 politics-related slugs including figures, policy, international"
    - "Category check happens BEFORE fetch_market_data HTTP calls in scan loop"
    - "Closed/resolved markets are filtered out at the events endpoint level"
    - "Duplicate condition_ids are skipped in the scan loop"
  artifacts:
    - path: "scout/filters.py"
      provides: "POLITICS_CATEGORIES set with ~90 slugs"
      contains: "POLITICS_CATEGORIES"
    - path: "scout/pipeline.py"
      provides: "Early category exit + dedup in scan loop"
      contains: "seen_ids"
    - path: "scout/clients/gamma.py"
      provides: "Closed market filtering at fetch level"
  key_links:
    - from: "scout/pipeline.py"
      to: "scout/filters.py"
      via: "imports POLITICS_CATEGORIES for early category check"
      pattern: "POLITICS_CATEGORIES"
---

<objective>
Fix scan pipeline to return actual markets instead of 0. Four targeted fixes:
expand category whitelist from 19 to ~90 slugs, move category check before
expensive fetch_market_data calls, skip closed/resolved markets at source,
and deduplicate market IDs.

Purpose: Make `scout scan --phase1-only --dry-run` actually produce results
instead of filtering everything out and wasting 90+ minutes on dead markets.

Output: Three modified files with all four fixes applied.
</objective>

<execution_context>
@C:/Users/Eyal/.claude/get-shit-done/workflows/execute-plan.md
@C:/Users/Eyal/.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@scout/filters.py
@scout/pipeline.py
@scout/clients/gamma.py

<interfaces>
From scout/models.py:
```python
class Market(BaseModel):
    condition_id: str = Field(alias="conditionId")
    question: str
    category: str | None = None
    active: bool = True
    end_date: datetime | None = Field(alias="endDate", default=None)
    # ... other fields
```

From scout/filters.py:
```python
class FilterConfig:
    allowed_categories: list[str]  # Currently 19 slugs, needs ~90

def run_structural_filters(market: MarketData, config: FilterConfig | None = None) -> FilterResult
```

From scout/clients/gamma.py:
```python
class GammaClient:
    async def fetch_active_markets_via_events(self, max_pages: int = 50) -> list[Market]
```
</interfaces>
</context>

<tasks>

<task type="auto">
  <name>Task 1: Expand category whitelist and add closed-market filtering</name>
  <files>scout/filters.py, scout/clients/gamma.py</files>
  <action>
**scout/filters.py — Expand category whitelist:**

1. Add a module-level `POLITICS_CATEGORIES: set[str]` containing ~90 slugs. Use a `frozenset` for immutability and O(1) lookup. Organize by sub-group with inline comments:

```
# Direct politics
"politics", "geopolitics", "elections", "primaries", "nov-4-elections",
"us-presidential-election", "global-elections", "world-elections",
"senate-elections", "primary-elections", "midterms",

# US government/policy
"congress", "supreme-court", "scotus", "us-government", "trump-presidency",
"tariffs", "executive-orders", "government-shutdown", "debt-ceiling",
"immigration", "gun-control", "abortion", "healthcare-policy",

# Political figures
"trump", "donald-trump", "kamala", "kamala-harris", "biden", "joe-biden",
"vance", "jd-vance", "obama", "elon-musk", "desantis", "ron-desantis",
"nikki-haley", "vivek-ramaswamy", "rfk", "robert-kennedy",
"newsom", "gavin-newsom", "pete-buttigieg",

# International politics / geopolitics
"ukraine", "russia", "gaza", "israel", "china", "taiwan", "iran",
"north-korea", "india", "brazil", "mexico", "nato", "eu",
"european-union", "united-nations", "middle-east", "africa",
"world", "world-affairs", "foreign-policy", "macro-geopolitics",
"military-action", "war", "conflict", "sanctions",

# Economic policy
"fed", "federal-reserve", "fed-rates", "interest-rate", "interest-rates",
"inflation", "gdp", "recession", "economy", "economic-policy",
"trade", "trade-war", "fiscal-policy", "monetary-policy",
"stimulus", "treasury", "bonds",

# Nuclear / conflict
"nuclear", "nuke", "combats",

# Legal / fraud / investigations
"fraud", "minnesota-fraud", "epstein", "indictment", "impeachment",
"investigation", "trial", "court", "legal",

# Policy areas
"climate", "climate-change", "energy-policy", "crypto-regulation",
"ai-regulation", "tech-policy", "education-policy",
"social-security", "medicare"
```

2. Update `FilterConfig.allowed_categories` default to use `list(POLITICS_CATEGORIES)` so it stays compatible with the existing list[str] type hint.

3. In `run_structural_filters()`, change the category check (line ~170-171) to use a set for O(1) lookup instead of building `allowed_lower` list each call:
   ```python
   allowed_set = {c.lower() for c in config.allowed_categories}
   if category is None or category.lower() not in allowed_set:
   ```

**scout/clients/gamma.py — Skip closed/resolved markets:**

4. In `fetch_active_markets_via_events()`, inside the inner loop over `nested_markets` (around line 147), add a check BEFORE Market parsing:
   - Skip if `m.get("closed") == True` or `m.get("active") == False`
   - Skip if `m.get("endDate")` is non-None and parses to a datetime in the past (use `datetime.fromisoformat` with UTC comparison, wrapped in try/except for malformed dates)
   - Log at DEBUG level when skipping closed markets
   - Add a counter for skipped closed markets, log the total at INFO level after the pagination loop

This prevents the 11,821 (51%) fetch failures from even entering the pipeline.
  </action>
  <verify>
    <automated>cd C:/dev/github/personal/polymarket_scout && python -c "from scout.filters import POLITICS_CATEGORIES, FilterConfig; fc = FilterConfig(); assert len(POLITICS_CATEGORIES) >= 80, f'Only {len(POLITICS_CATEGORIES)} categories'; assert isinstance(POLITICS_CATEGORIES, frozenset); assert 'trump' in POLITICS_CATEGORIES; assert 'fed-rates' in POLITICS_CATEGORIES; assert 'ukraine' in POLITICS_CATEGORIES; print(f'OK: {len(POLITICS_CATEGORIES)} categories in frozenset')"</automated>
  </verify>
  <done>POLITICS_CATEGORIES frozenset has 80+ slugs covering all sub-groups. FilterConfig defaults use it. gamma.py skips closed/expired markets before Market parsing.</done>
</task>

<task type="auto">
  <name>Task 2: Category-first filtering and deduplication in scan loop</name>
  <files>scout/pipeline.py</files>
  <action>
In `_scan_markets_impl()`, make two changes to the scan loop:

**Deduplication (before the loop):**
1. Add `seen_ids: set[str] = set()` before the `for gm in gamma_markets:` loop.
2. At the top of the loop body, check `if condition_id in seen_ids: continue` and log at DEBUG. Add a `_rej_duplicate` counter, log it in the final breakdown.
3. Add `seen_ids.add(condition_id)` after the check.

**Category-first filtering (before fetch_market_data):**
4. After dedup check and BEFORE the `fetch_market_data(condition_id)` call (line ~249), add early category exit:
   ```python
   # Early category check — gm.category already populated from /events tags.
   # Skip expensive fetch_market_data + CLOB midpoint call for non-politics markets.
   from scout.filters import POLITICS_CATEGORIES
   if gm.category is None or gm.category.lower() not in {c.lower() for c in POLITICS_CATEGORIES}:
       logger.debug("scan_markets: skipping %s — category '%s' not in politics set", condition_id, gm.category)
       _rej_category += 1
       continue
   ```
   Note: Move the `POLITICS_CATEGORIES` import to the top of the function (or file-level) rather than inside the loop. Pre-compute `_allowed_lower = {c.lower() for c in POLITICS_CATEGORIES}` once before the loop for efficiency.

5. Update the filter breakdown log line to include `duplicate=_rej_duplicate` and `early_category=_rej_early_category` (use a separate counter for the early exit vs the structural filter category rejection to distinguish).

This ensures every market that fails category never makes the expensive `fetch_market_data()` HTTP call (~150ms CLOB midpoint + Gamma fetch).
  </action>
  <verify>
    <automated>cd C:/dev/github/personal/polymarket_scout && python -c "
import ast, sys
with open('scout/pipeline.py') as f:
    source = f.read()
tree = ast.parse(source)

# Check seen_ids exists
assert 'seen_ids' in source, 'Missing seen_ids dedup set'

# Check POLITICS_CATEGORIES import
assert 'POLITICS_CATEGORIES' in source, 'Missing POLITICS_CATEGORIES import in pipeline.py'

# Check early category check is BEFORE fetch_market_data
lines = source.split('\n')
early_cat_line = None
fetch_line = None
for i, line in enumerate(lines):
    if 'POLITICS_CATEGORIES' in line and 'gm.category' in line:
        early_cat_line = i
    if early_cat_line and 'fetch_market_data' in line and 'condition_id' in line:
        fetch_line = i
        break
assert early_cat_line is not None, 'No early category check found'
assert fetch_line is not None, 'No fetch_market_data found after category check'
assert early_cat_line < fetch_line, f'Category check (line {early_cat_line}) must be before fetch (line {fetch_line})'
print(f'OK: early category at line {early_cat_line}, fetch at line {fetch_line}')
print('OK: dedup and early-category-exit verified')
"</automated>
  </verify>
  <done>Duplicate condition_ids are skipped via seen_ids set. Category is checked from events data BEFORE any per-market HTTP calls. Both counters appear in the filter breakdown log.</done>
</task>

</tasks>

<verification>
All three files compile without errors:
```bash
python -c "from scout.filters import POLITICS_CATEGORIES, FilterConfig, run_structural_filters; print('filters OK')"
python -c "from scout.pipeline import scan_markets; print('pipeline OK')"
python -c "from scout.clients.gamma import GammaClient; print('gamma OK')"
```
</verification>

<success_criteria>
1. POLITICS_CATEGORIES frozenset contains 80+ politics-related slugs
2. FilterConfig defaults to the expanded set
3. Category check in run_structural_filters uses set lookup (O(1))
4. scan_markets checks category BEFORE fetch_market_data call
5. scan_markets deduplicates condition_ids via seen_ids set
6. GammaClient.fetch_active_markets_via_events skips closed/expired markets
7. All three modules import cleanly
</success_criteria>

<output>
After completion, create `.planning/quick/7-fix-scan-pipeline-expand-category-whitel/7-SUMMARY.md`
</output>
