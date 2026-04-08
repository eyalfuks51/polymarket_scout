---
phase: 31-news-action-engine
plan: "01"
subsystem: news-reeval
tags: [news, reeval, bear-bull, action-engine, dataclass, async]
dependency_graph:
  requires:
    - scout/news_checker.py (_extract_json)
    - scout/db/models.py (PaperTradeLogRow)
  provides:
    - ReEvalResult dataclass
    - reeval_on_news() async function
    - _compute_action() pure Python logic
  affects:
    - plan 31-02 (execution: DB writes, alerts, CLI)
tech_stack:
  added: []
  patterns:
    - Bear/Bull Sonnet mini-debate (no Calibrator) via asyncio.gather + asyncio.to_thread
    - Pure Python threshold logic (all decisions deterministic, no LLM involvement)
    - Fail-closed spread=None guard (same pattern as Phase 26 trade quality guards)
key_files:
  created:
    - scout/news_reeval.py
    - tests/test_news_reeval.py
  modified: []
decisions:
  - "_compute_action uses strict >5pp threshold (5.0pp itself returns HOLD, 5.1pp returns ADD/EXIT)"
  - "exit_reason distinguishes news_take_profit (spread evaporated + delta_pp positive) from news_stop_loss (all other exits)"
  - "Bear/Bull agents use Sonnet (speed priority) with no Calibrator stage — synthesis is arithmetic average of two probability estimates"
metrics:
  duration: 15 min
  completed_date: "2026-04-08"
  tasks_completed: 2
  files_created: 2
---

# Phase 31 Plan 01: News Re-Evaluation Engine Summary

**One-liner:** Bear/Bull Sonnet mini-debate engine synthesizing HOLD/ADD/EXIT decisions from averaged YES-probability estimates, with fail-closed spread guard and strict >5pp threshold.

## What Was Built

`scout/news_reeval.py` — the decision engine for position management triggered by material news events.

### ReEvalResult Dataclass (15 fields)

Captures the full output of a Bear/Bull mini-debate:
- `condition_id`, `market_question`, `side` — trade identity
- `original_fair_value`, `updated_fair_value`, `delta_pp` — probability shift
- `action` — "HOLD", "ADD", or "EXIT"
- `reasoning` — synthesized one-paragraph explanation
- `news_summary` — passed through from NewsCheckResult
- `bear_argument`, `bull_argument` — agent-generated arguments
- `bear_prob`, `bull_prob` — raw probability estimates from each agent
- `exit_reason` — "news_stop_loss" | "news_take_profit" | None
- `checked_at` — UTC timestamp

### _compute_action() — Pure Python Threshold Logic

No LLM involvement. Deterministic rules:

| Condition | Action |
|-----------|--------|
| spread=None | EXIT (news_stop_loss — fail-closed) |
| spread*100 < 3pp | EXIT (news_take_profit or news_stop_loss based on delta direction) |
| toward > 5pp (strict) | ADD |
| toward < -5pp (strict) | EXIT (news_stop_loss) |
| else | HOLD |

Side-awareness: `toward = delta_pp` for YES positions, `toward = -delta_pp` for NO positions.

### reeval_on_news() — Async Orchestrator

- Builds shared user_prompt from trade fields + news_summary
- Runs Bear and Bull Sonnet agents in parallel via `asyncio.gather(asyncio.to_thread(...))`
- Synthesizes `updated_fair_value = (bear_prob + bull_prob) / 2.0`
- Computes `delta_pp`, `spread`, then calls `_compute_action()`
- Returns populated `ReEvalResult`

## Tests

`tests/test_news_reeval.py` — 9 unit tests covering all threshold cases:
- ADD: YES+6pp, NO-6pp
- EXIT: YES-6pp, NO+6pp, spread<3pp, spread=None, spread=None+negative delta
- HOLD: +4.9pp (below threshold), exactly +5.0pp (strict greater-than)

All tests are pure Python (no LLM calls, no mocking needed).

## Deviations from Plan

### Auto-combined Task 1 and Task 2 implementation

**Found during:** Task 1 GREEN phase

**Reason:** The `reeval_on_news()` function and Bear/Bull agents are logically inseparable from the module structure. Writing `scout/news_reeval.py` once with all components is cleaner than writing it in two stages.

**Impact:** Both tasks committed under the Task 1 GREEN commit (`c782d02`). No behavioral deviation — all specified functionality is present and verified.

## Self-Check: PASSED

Files exist:
- `scout/news_reeval.py` — FOUND
- `tests/test_news_reeval.py` — FOUND

Commits exist:
- `91cf746` — test(31-01): add failing tests
- `c782d02` — feat(31-01): implement ReEvalResult + _compute_action + reeval_on_news

All 9 tests pass. All imports verified. No pre-existing tests broken by new code.
