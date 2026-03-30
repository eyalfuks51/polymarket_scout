---
phase: 12-whale-tracker-restoration
verified: 2026-03-30T09:00:00Z
status: passed
score: 4/4 must-haves verified
re_verification: false
---

# Phase 12: Whale Tracker Restoration — Verification Report

**Phase Goal:** The whale panel on the dashboard displays real large-trade activity, restoring the signal that has been contributing zero to composite scores
**Verified:** 2026-03-30T09:00:00Z
**Status:** passed
**Re-verification:** No — initial verification

---

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Whale trades from the Data API are not silently filtered out by the time-window comparison | VERIFIED | `cutoff_s` is computed via `.timestamp()` with no `* 1000` multiplier (whale.py:94-97). Regression test `test_seconds_timestamp_recent_trade_kept` proves a 1-hour-old seconds-based timestamp passes the filter. |
| 2 | Whale signal contributes a non-zero value to at least one composite score during a scan | VERIFIED | `pipeline.py:249-268` shows `_whale_tracker.get_signal()` called per market and result passed as `whale_signal=item.get("whale_signal")` to `compute_composite_score`. composite.py:83-86 assigns `whale_component=1.0` when aligned + direction matches. Live smoke test: 100 trades, aligned=True, vol=$1.4M. |
| 3 | The whale panel on the dashboard shows whale trade entries after a scan covers active high-volume markets | VERIFIED | `routes.py:450-473` — `GET /whales` queries `WhaleTradeRow` joined to `MarketRow`, ordered by `detected_at desc`, limit 100. `persist_whale_trades` is called during `get_signal` when a session is provided (pipeline.py:249-250 passes `self.session`). Token ID now reads `trade.get("asset", "")` — correct field. |
| 4 | The root cause is documented in a code comment at the fix site | VERIFIED | whale.py:90-93: explicit multi-line comment reads "Root cause of zero whale data (Phase 12): API returns timestamp in seconds, not milliseconds. The original code multiplied cutoff by 1000, making every trade appear 'too old' (1.77e9 < 1.77e12 always false), silently dropping ALL trades. Fixed: cutoff stays in seconds." |

**Score:** 4/4 truths verified

---

## Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `scout/analysis/whale.py` | Fixed whale tracker with correct timestamp comparison and field mapping | VERIFIED | `cutoff_s` uses `.timestamp()` (seconds, no `* 1000`). `persist_whale_trades` reads `trade.get("asset", "")`. Default `min_trade_usd=5_000.0`. Root cause comment present at line 90. |
| `tests/test_whale.py` | Updated tests matching real Data API response shape | VERIFIED | `_make_trade` helper uses `"asset"` field, numeric `size`/`price`/`timestamp` in seconds. 5 new regression test classes: `TestTimestampSecondsBugFix` (3 tests), `TestAssetFieldBugFix` (2 tests). Total test count grew from 15 to 20. |

---

## Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `scout/analysis/whale.py` | `https://data-api.polymarket.com/trades` | httpx GET with filterAmount param | VERIFIED | `_DATA_API_BASE = "https://data-api.polymarket.com"` + `_TRADES_PATH = "/trades"`. `fetch_whale_trades` sends `filterAmount=int(min_trade_usd)`. Live smoke test confirmed 100 trades returned. |
| `scout/analysis/whale.py` | `scout/analysis/composite.py` | WhaleSignal passed to compute_composite_score | VERIFIED | `pipeline.py:249-268` calls `_whale_tracker.get_signal()`, stores as `item["whale_signal"]`, passes to `compute_composite_score(whale_signal=item.get("whale_signal"))`. composite.py imports `WhaleSignal` at line 7. |
| `scout/api/routes.py` | `scout/db/models.py` | WhaleTradeRow query for /whales endpoint | VERIFIED | routes.py:22 imports `WhaleTradeRow`. routes.py:453-458 queries `session.query(WhaleTradeRow, MarketRow).join(MarketRow, WhaleTradeRow.condition_id == MarketRow.condition_id).order_by(WhaleTradeRow.detected_at.desc()).limit(100)`. |

---

## Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|------------|-------------|--------|----------|
| QUAL-02 | 12-01-PLAN.md | Whale tracker displays data on dashboard (root cause diagnosed, threshold adjusted or API fixed) | SATISFIED | Two bugs fixed: timestamp unit mismatch (ms vs s) and wrong field name (`asset_id` → `asset`). Default threshold lowered $10K → $5K. REQUIREMENTS.md marks QUAL-02 complete, mapped to Phase 12. |

No orphaned requirements found for Phase 12 in REQUIREMENTS.md.

---

## Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| — | — | None detected | — | — |

Scanned `scout/analysis/whale.py` and `tests/test_whale.py` for TODO/FIXME/placeholder/`return null`/empty handlers. None present. The `asset_id` field name is confirmed absent from `whale.py` (grep returns zero matches outside of the inline comment on line 196).

---

## Human Verification Required

### 1. Dashboard Whale Panel — Visual Confirmation

**Test:** Run a full scan against active markets, then open the dashboard `/whales` tab.
**Expected:** Whale trade rows appear showing question, side (YES/NO), size in USD, price, and detected timestamp. Previously the panel was empty on every scan.
**Why human:** Visual rendering of the React component and actual network data flowing into the panel cannot be confirmed via static analysis.

---

## Summary

Both root causes of the zero-whale-data problem are fixed and verified in the code:

1. **Timestamp unit mismatch (primary)** — `cutoff_s` is now computed in seconds (`.timestamp()` without `* 1000`). The original code produced a cutoff ~1000x too large, causing every trade with a seconds-based timestamp to appear "too old". Regression tests `TestTimestampSecondsBugFix` guard this permanently.

2. **Field name mismatch** — `persist_whale_trades` now reads `trade.get("asset", "")`. The prior `asset_id` key does not exist in the real API response, causing all persisted rows to have an empty `token_id`. Regression test `TestAssetFieldBugFix.test_persist_reads_asset_field_not_asset_id` guards this.

The pipeline integration chain is fully wired: `WhaleTracker.get_signal()` is called per market in `pipeline.py`, the resulting `WhaleSignal` is fed to `compute_composite_score`, and persisted rows are served by the `/whales` API endpoint to the dashboard. Live verification showed 100 trades, $1.4M volume, aligned signal after the fix.

QUAL-02 is satisfied. The one remaining item (visual dashboard confirmation) requires a human to run a live scan.

---

_Verified: 2026-03-30T09:00:00Z_
_Verifier: Claude (gsd-verifier)_
