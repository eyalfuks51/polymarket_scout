---
phase: quick-4
plan: 01
subsystem: market-data / scan-pipeline
tags: [category-filter, gamma-api, scan, filters]
dependency_graph:
  requires: []
  provides: [working-category-extraction, politics-market-filter]
  affects: [scout/pipeline.py, scout/clients/gamma.py, scout/models.py, scout/filters.py]
tech_stack:
  added: []
  patterns: [events-endpoint-scan, slug-based-category-matching]
key_files:
  created: []
  modified:
    - scout/models.py
    - scout/filters.py
    - scout/clients/gamma.py
    - scout/pipeline.py
    - tests/test_filters.py
    - tests/test_gamma.py
decisions:
  - Use /events endpoint (not /markets) for scanning — only path that returns tags
  - Use tag slug (not label) as category value — slugs are stable and lowercase-safe
  - First tag slug in event.tags becomes the market category
  - FilterConfig whitelist uses slugs: politics, geopolitics, midterms, us-presidential-election, world, etc.
metrics:
  duration: ~35 min
  completed: 2026-04-01
  tasks: 2
  files: 6
---

# Quick Task 4: Fix Category Extraction from Gamma API — Summary

**One-liner:** Category extraction via /events endpoint tags with slug-based politics whitelist, unblocking 567/1814 (31%) markets from category rejection.

## What Was Built

### Root Cause Analysis (Task 1)

The diagnostic probe revealed two root causes:

1. The `/markets` endpoint NEVER returns tags in the market dict OR in embedded `events[]`. Neither `market.category`, `market.tags`, `events[0].category`, nor `events[0].tags` are ever populated. The plan's assumption about `events[0].category/tags` being available in the markets endpoint was incorrect.

2. The `/events` endpoint DOES return events with `tags` — a list of `{label, slug}` dicts. This is the correct source for category data.

3. `FilterConfig.allowed_categories` only had `["politics", "geopolitics"]` but Polymarket uses tag slugs like "midterms", "us-presidential-election", "world", "foreign-policy", etc.

### Fixes Applied (Task 2)

**scout/models.py — Market._parse_gamma_tokens:**
- Added category extraction from `events[0].tags` at the end of the validator
- Iterates tags list, uses the first tag's `slug` as the category value
- Only fires when `data.category` is not already set
- Slug extraction: `tag.get("slug") or tag.get("label")` — slugs preferred for filter matching

**scout/clients/gamma.py — GammaClient:**
- Added `fetch_active_markets_via_events(max_pages)` method using `/events` endpoint
- For each event: extracts first tag slug as category, injects it into each nested market dict
- Also injects a synthetic `events[{"tags": tags}]` so Market validator can also extract via standard path
- Normalizes field name differences: `liquidityNum` falls back to `liquidityClob`; `volume24hr` defaults to 0.0
- Added `_fetch_events_page()` with retry support

**scout/pipeline.py — scan_markets:**
- Changed `gamma.fetch_active_markets(max_pages=50)` to `gamma.fetch_active_markets_via_events(max_pages=50)`
- This is the critical pipeline change that enables category to flow through to filters

**scout/filters.py — FilterConfig.allowed_categories:**
- Expanded from 2 entries to 21 entries with actual Polymarket tag slugs
- Added: midterms, us-presidential-election, global-elections, world-elections, senate-elections, primary-elections, world, world-affairs, foreign-policy, macro-geopolitics, middle-east, military-action, congress, supreme-court, us-government, trump-presidency
- Filter logic unchanged (case-insensitive `category.lower() in allowed_lower`)

**tests/test_filters.py:**
- Updated `test_allowed_categories_default` to verify midterms, us-presidential-election, world, foreign-policy
- Added 7 new test cases: elections, elections_label, world, foreign_policy, midterms, us_presidential_election, trump_presidency, military_action

**tests/test_gamma.py:**
- Added 4 new `TestMarketModel` tests verifying category extraction from events[0].tags:
  - `test_category_extracted_from_events_tags` — politics slug extracted
  - `test_category_extracted_uses_first_tag_slug` — geopolitics slug extracted
  - `test_category_not_overwritten_when_already_set` — existing category preserved
  - `test_category_none_when_no_events_tags` — None when tags absent

## Verification Results

- `pytest tests/test_filters.py tests/test_gamma.py`: **66 passed**
- Live scan: 567 politics-related markets out of 1814 fetched (31%) — up from 0%
- All 2982 markets from 2-page fetch have non-None category (100%)

## Deviations from Plan

### Auto-added: GammaClient.fetch_active_markets_via_events (Rule 2 — Missing Critical Functionality)

**Found during:** Task 1 diagnostic
**Issue:** The plan assumed `events[0].tags` would be populated in the `/markets` endpoint response. The actual API never returns tags in `/markets` or its embedded events. The only way to get tags is the `/events` endpoint.
**Fix:** Added `fetch_active_markets_via_events()` to GammaClient and updated `scan_markets` in pipeline.py to use it. This required also modifying `scout/pipeline.py` (not in the plan's file list).
**Files modified:** `scout/clients/gamma.py`, `scout/pipeline.py`

### Auto-adjusted: Category uses slug (not label) (Rule 1 — Bug prevention)

**Found during:** Task 2 implementation
**Issue:** Tag labels like "Trump Presidency" would not match the whitelist entry "trump-presidency" (space vs hyphen). Using slugs (always lowercase, hyphenated) ensures consistent matching with the lowercase whitelist.
**Fix:** Model validator and GammaClient both extract `tag.get("slug")` as the primary category value.

## Self-Check: PASSED

Files exist:
- FOUND: C:/dev/github/personal/polymarket_scout/scout/models.py
- FOUND: C:/dev/github/personal/polymarket_scout/scout/filters.py
- FOUND: C:/dev/github/personal/polymarket_scout/scout/clients/gamma.py
- FOUND: C:/dev/github/personal/polymarket_scout/scout/pipeline.py
- FOUND: C:/dev/github/personal/polymarket_scout/tests/test_filters.py
- FOUND: C:/dev/github/personal/polymarket_scout/tests/test_gamma.py

Commits exist:
- FOUND: 1feb07b — fix(quick-4): extract category from events endpoint tags, expand politics whitelist
