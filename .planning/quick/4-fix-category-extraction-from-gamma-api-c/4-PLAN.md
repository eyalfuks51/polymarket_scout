---
phase: quick-4
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - scout/models.py
  - scout/filters.py
  - tests/test_filters.py
autonomous: true
must_haves:
  truths:
    - "Markets with politics-related events pass the category filter"
    - "Category is extracted from events[0] in Gamma API response when top-level category is absent"
    - "The allowed_categories whitelist includes actual Polymarket category strings"
  artifacts:
    - path: "scout/models.py"
      provides: "Category extraction from events[] array"
      contains: "events"
    - path: "scout/filters.py"
      provides: "Expanded category whitelist"
      contains: "allowed_categories"
  key_links:
    - from: "scout/models.py"
      to: "scout/filters.py"
      via: "Market.category field populated from events[]"
      pattern: "category"
---

<objective>
Fix category extraction so politics markets pass the structural filter instead of all 5000 being rejected with category=None.

Two root causes:
1. The Gamma /markets endpoint returns category inside the `events[]` array (at `events[0].category` or `events[0].tags`), NOT at the market top level. The Market model never extracts it.
2. The FilterConfig whitelist only has ["politics", "geopolitics"] but Polymarket uses different strings like "Politics", "US-current-affairs", "World", "Elections", etc.

Purpose: Unblock the entire v2.0 scan pipeline -- currently 100% of markets fail at category filter.
Output: Working category extraction + correct whitelist so politics markets pass filters.
</objective>

<execution_context>
@C:/Users/Eyal/.claude/get-shit-done/workflows/execute-plan.md
@C:/Users/Eyal/.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@scout/models.py
@scout/filters.py
@scout/market_data.py
@scout/clients/gamma.py
@tests/test_filters.py
</context>

<tasks>

<task type="auto">
  <name>Task 1: Probe Gamma API to discover actual category/tag field locations</name>
  <files>None (diagnostic only)</files>
  <action>
Write and run a short diagnostic script that fetches 10 markets from the Gamma API and prints the raw JSON fields related to category. Specifically:

1. Use httpx to GET https://gamma-api.polymarket.com/markets?active=true&closed=false&limit=10
2. For each raw market dict, print:
   - `market.get("category")` (top-level)
   - `market.get("events")` — dump the full events array structure
   - `market.get("tags")` — if present
   - The market question (for human context)
3. Identify:
   - Where category actually lives (events[0].category? events[0].tags? market.tags?)
   - What the actual category string values are (e.g., "Politics", "US-current-affairs", "Sports", etc.)

This is a READ-ONLY diagnostic. Do NOT modify any source files yet. Save output for Task 2.

Run with: `cd /c/dev/github/personal/polymarket_scout && python -c "SCRIPT_HERE"` or a temp file.
  </action>
  <verify>
    <automated>echo "Diagnostic output reviewed — category field location and values identified"</automated>
  </verify>
  <done>Know exactly where category lives in the Gamma API response and what string values Polymarket uses for politics-related markets.</done>
</task>

<task type="auto">
  <name>Task 2: Fix Market model category extraction and expand FilterConfig whitelist</name>
  <files>scout/models.py, scout/filters.py, tests/test_filters.py</files>
  <action>
Based on Task 1 findings, make these changes:

**scout/models.py — Market._parse_gamma_tokens validator:**
Add category extraction from the events array. In the existing `_parse_gamma_tokens` model_validator (mode="before"), AFTER the token parsing block, add:

```python
# Extract category from events[] if top-level category is absent
if not data.get("category"):
    events = data.get("events", [])
    if events and isinstance(events, list) and len(events) > 0:
        event = events[0]
        if isinstance(event, dict):
            # Try category field first, then fall back to tags
            cat = event.get("category")
            if cat:
                data["category"] = cat
            elif event.get("tags"):
                # tags may be a list of dicts with label/slug or just strings
                tags = event.get("tags", [])
                # Extract first tag as category fallback
                if isinstance(tags, list) and tags:
                    first_tag = tags[0]
                    if isinstance(first_tag, dict):
                        data["category"] = first_tag.get("label") or first_tag.get("slug", "")
                    elif isinstance(first_tag, str):
                        data["category"] = first_tag
```

IMPORTANT: Adjust this logic based on actual Task 1 findings. The above is a template — the real field path may differ. For example if category is directly on the market dict under a different key, or if tags is a simple list of strings, adapt accordingly.

**scout/filters.py — FilterConfig.allowed_categories:**
Expand the default whitelist based on Task 1 findings. Expected update (adjust based on actual values found):

```python
allowed_categories: list[str] = field(
    default_factory=lambda: [
        "politics", "geopolitics",
        # Add actual Polymarket category strings discovered in Task 1:
        # e.g., "Politics", "US-current-affairs", "World", "Elections", etc.
    ]
)
```

The category check is already case-insensitive (line 146-147: `category.lower() not in allowed_lower`), so only add lowercase-unique entries. For example if Polymarket uses "Politics" and your list has "politics", that already works. But if they use "us-current-affairs" or "world", add those.

Also update the module docstring line 7 to reflect the expanded list.

**tests/test_filters.py:**
1. Update `TestCategoryFilter` to add test cases for newly discovered category strings (e.g., test_us_current_affairs_passes, test_world_passes).
2. Update `TestFilterConfigDefaults.test_allowed_categories_default` to verify the expanded whitelist.
3. Keep existing tests passing — "Politics" and "geopolitics" must still work.

After changes, verify with a live scan to confirm markets now pass category filter:
```bash
cd /c/dev/github/personal/polymarket_scout && python -m scout.pipeline --phase1-only 2>&1 | head -50
```
Or a simpler check: fetch one known politics market and verify category is populated:
```bash
cd /c/dev/github/personal/polymarket_scout && python -m scout.market_data <CONDITION_ID_FROM_TASK_1>
```
  </action>
  <verify>
    <automated>cd /c/dev/github/personal/polymarket_scout && python -m pytest tests/test_filters.py -x -q</automated>
  </verify>
  <done>
- Market.category is populated from events[] when top-level category is None
- FilterConfig whitelist includes all Polymarket politics-related category strings
- Existing tests pass, new tests cover expanded categories
- A live scan shows markets passing the category filter (category != None in logs)
  </done>
</task>

</tasks>

<verification>
1. `python -m pytest tests/test_filters.py -x -q` — all tests pass
2. `python -m scout.market_data <some_condition_id>` — shows a non-None category
3. Live scan log shows category filter no longer rejecting 100% of markets
</verification>

<success_criteria>
- Category extraction works for Gamma API markets (category populated from events[])
- Whitelist expanded to match actual Polymarket category strings
- Politics markets pass the category filter
- All existing + new tests pass
</success_criteria>

<output>
After completion, create `.planning/quick/4-fix-category-extraction-from-gamma-api-c/4-SUMMARY.md`
</output>
