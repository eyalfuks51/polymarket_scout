---
phase: 19-pipeline-integration
plan: "02"
subsystem: notifications
tags: [telegram, pipeline, alerts, v2]
dependency_graph:
  requires: [19-01]
  provides: [PIPE-04]
  affects: [scout/notifications/telegram.py, scout/pipeline.py, scout/cli/bridge.py]
tech_stack:
  added: []
  patterns: [HTML Telegram formatting, non-fatal async Telegram dispatch, TDD red-green]
key_files:
  created:
    - tests/test_telegram_v2.py
  modified:
    - scout/notifications/telegram.py
    - scout/pipeline.py
    - scout/cli/bridge.py
decisions:
  - send_v2_signal reads edge from fv_result (not debate_result) for accurate pp display
  - TelegramNotifier created once per scan_markets call, closed after all debates complete
  - Telegram failures are non-fatal in both scan and analyze paths (caught, logged at WARNING)
  - dry_run suppresses sends in both scan_markets and _analyze_async; logs intent explicitly
  - analyze CLI --dry-run flag passed through to _analyze_async (same pattern as scan)
metrics:
  duration_min: 10
  completed_date: "2026-03-31"
  tasks_completed: 2
  files_modified: 4
---

# Phase 19 Plan 02: Telegram v2 Signal Alerts Summary

**One-liner:** HTML-formatted BUY_YES/BUY_NO Telegram alerts with full PIPE-04 fields wired into scan_markets and analyze CLI with non-fatal dispatch and --dry-run suppression.

## What Was Built

### Task 1: format_v2_signal_message + send_v2_signal (TDD)

Added two methods to `TelegramNotifier` in `scout/notifications/telegram.py`:

**`format_v2_signal_message`** — produces HTML like:
```
<b>BUY_YES Signal</b>

<b>Market:</b> Will X happen?
<b>Market Price:</b> 45.0%
<b>Calibrated Prob:</b> 62.0%
<b>Edge:</b> +17.0% (17.0pp)
<b>Confidence:</b> HIGH

<b>Bear:</b> One-line bear case
<b>Bull:</b> One-line bull case

<i>Analysis cost: $0.023</i>
```

**`send_v2_signal(report: AnalysisReport)`** — extracts fields from the report, calls `format_v2_signal_message`, dispatches via `_send_message`. Returns `False` if not configured or `debate_result` is `None`.

8 tests in `tests/test_telegram_v2.py` covering all PIPE-04 fields, BUY_YES/BUY_NO headers, positive/negative edge formatting, unconfigured no-op, None debate_result no-op, and successful send path.

### Task 2: Pipeline Wiring

**`scout/pipeline.py`:**
- `scan_markets` gains `dry_run: bool = False` parameter
- `_scan_markets_impl` creates a `TelegramNotifier` once at scan start from env vars
- After each debate, if `recommendation in ("BUY_YES", "BUY_NO")`: fires `send_v2_signal` (non-fatal, wrapped in try/except)
- If `dry_run=True`: logs `"DRY RUN: would send Telegram alert for ..."` instead
- Notifier closed via `notifier.close()` after all debates complete (finally-guarded)

**`scout/cli/bridge.py`:**
- `_scan_v2_async` passes `dry_run` through to `scan_markets`
- `_analyze_async` gains `dry_run: bool = False` parameter; fires `send_v2_signal` after displaying debate result panel for BUY signals
- `analyze` CLI command gains `--dry-run` flag

## Commits

| Hash | Description |
|------|-------------|
| 0f48864 | feat(19-02): add format_v2_signal_message and send_v2_signal to TelegramNotifier |
| e786ebd | feat(19-02): wire Telegram send_v2_signal into scan_markets and analyze CLI |

## Verification

- `py -m pytest tests/test_telegram_v2.py -x -v` — 8 passed
- `scan_markets` signature: `(phase1_only=False, top_n=5, dry_run=False)`
- `TelegramNotifier` dir includes `format_v2_signal_message` and `send_v2_signal`
- 24 total tests (telegram_v2 + pipeline_v2 + telegram_notifier) all pass

## Deviations from Plan

None - plan executed exactly as written.

## Self-Check: PASSED
