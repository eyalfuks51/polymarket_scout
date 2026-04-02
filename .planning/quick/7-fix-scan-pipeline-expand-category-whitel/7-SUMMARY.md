---
phase: quick-7
plan: 01
subsystem: pipeline/filters/gamma-client
tags: [filters, pipeline, scan, performance, dedup]
dependency_graph:
  requires: []
  provides: [POLITICS_CATEGORIES frozenset, early-category-exit, scan-dedup, closed-market-skip]
  affects: [scout/filters.py, scout/pipeline.py, scout/clients/gamma.py]
tech_stack:
  added: []
  patterns: [frozenset for O(1) category lookup, early-exit before HTTP call, seen_ids dedup set]
key_files:
  created: []
  modified:
    - scout/filters.py
    - scout/pipeline.py
    - scout/clients/gamma.py
decisions:
  - POLITICS_CATEGORIES uses frozenset (not list) for immutability and O(1) lookup
  - _allowed_lower pre-computed once before the loop (not inside loop body)
  - Early category exit uses gm.category from /events before fetch_market_data HTTP call
  - Closed/expired market check added before Market parsing in gamma.py
  - _rej_early_category is a separate counter from _rej_category for log clarity
metrics:
  duration: 10 min
  completed_date: "2026-04-03"
  tasks_completed: 2
  files_modified: 3
---

# Quick Task 7: Fix Scan Pipeline — Expand Category Whitelist Summary

**One-liner:** Expanded POLITICS_CATEGORIES frozenset from 19 to 106 slugs, added early category exit and dedup in scan loop, and skip closed/expired markets in gamma.py before parsing.

## What Was Done

Four targeted fixes to make `scout scan --phase1-only --dry-run` return actual markets instead of filtering everything out and wasting time on dead markets.

### Task 1: Expand category whitelist + skip closed markets

**scout/filters.py:**
- Added `POLITICS_CATEGORIES: frozenset[str]` with 106 slugs organized by sub-group:
  direct politics, US government/policy, political figures, international geopolitics,
  economic policy, nuclear/conflict, legal/investigations, and policy areas
- `FilterConfig.allowed_categories` now defaults to `list(POLITICS_CATEGORIES)`
- Category check in `run_structural_filters()` uses `{c.lower() for c in config.allowed_categories}`
  for O(1) set lookup instead of building a list each call

**scout/clients/gamma.py:**
- In `fetch_active_markets_via_events()`, added closed/expired market skip BEFORE `Market(**m_enriched)` parsing:
  - Skips if `m.get("closed") is True` or `m.get("active") is False`
  - Skips if `endDate` parses to a datetime in the past (UTC comparison, malformed dates pass through)
  - Logs at DEBUG per skip; logs `skipped_closed` total at INFO after loop

### Task 2: Dedup + early category exit in scan loop

**scout/pipeline.py:**
- Imported `POLITICS_CATEGORIES` at module level
- Pre-computed `_allowed_lower` set once before the `for gm in gamma_markets:` loop
- Added `seen_ids: set[str] = set()` before loop; skips duplicate `condition_id` with `_rej_duplicate` counter
- Added early category check using `gm.category` from /events BEFORE `fetch_market_data()` call:
  - Saves ~150ms per non-politics market (CLOB midpoint + Gamma fetch)
  - Uses `_rej_early_category` counter (distinct from `_rej_category` from structural filters)
- Filter breakdown log now includes `duplicate=` and `early_category=` fields

## Deviations from Plan

None — plan executed exactly as written.

## Self-Check

All three modules import cleanly:
- `from scout.filters import POLITICS_CATEGORIES, FilterConfig, run_structural_filters` — OK
- `from scout.pipeline import scan_markets` — OK
- `from scout.clients.gamma import GammaClient` — OK

POLITICS_CATEGORIES has 106 slugs (plan required 80+). All specified slugs present: `trump`, `fed-rates`, `ukraine`.

## Self-Check: PASSED
