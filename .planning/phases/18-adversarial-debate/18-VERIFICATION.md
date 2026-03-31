---
phase: 18-adversarial-debate
verified: 2026-03-31T18:00:00Z
status: passed
score: 10/10 must-haves verified
re_verification: false
gaps: []
human_verification:
  - test: "Run py -m scout.debate <real_condition_id> end-to-end"
    expected: "Rich panel displays bear/bull cases, calibrated probability, edge, confidence, recommendation, and per-agent cost breakdown"
    why_human: "Requires live Anthropic API key and a real Polymarket condition_id; cannot verify Rich output formatting programmatically"
---

# Phase 18: Adversarial Debate Verification Report

**Phase Goal:** Users receive a three-agent adversarial debate (Bear/Bull/Calibrator) producing a confidence-rated recommendation that synthesizes both sides within ±10pp of the Phase 16 fair value
**Verified:** 2026-03-31T18:00:00Z
**Status:** PASSED
**Re-verification:** No — initial verification

---

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Bear agent produces 3-5 risk factors in a forceful skeptical argument | VERIFIED | `BearCase.risk_factors: list[str]` defined; BEAR_SYSTEM_PROMPT instructs 3-5 specific risk factors; parse validates field presence |
| 2 | Bull agent produces 3-5 success factors in a forceful optimistic argument | VERIFIED | `BullCase.success_factors: list[str]` defined; BULL_SYSTEM_PROMPT instructs 3-5 specific success factors; parse validates field presence |
| 3 | Bear and Bull agents run via asyncio.to_thread wrapping sync Anthropic client | VERIFIED | `_run_bear`/`_run_bull` both use `asyncio.to_thread(_call_api)` where `_call_api` calls `anthropic.Anthropic()` sync client (lines 412-431, 456-475) |
| 4 | Bear and Bull do NOT see each other's arguments or the Phase 16 fair value | VERIFIED | `_build_user_prompt()` includes market + context only, no `fair_value` or `market_price`; BEAR/BULL system prompts contain no anchoring references; `test_bear_system_prompt_no_fair_value` and `test_bear_system_prompt_no_market_price` pass |
| 5 | Both agents have web search enabled with max 5 uses | VERIFIED | Both `_run_bear` and `_run_bull` pass `{"type": "web_search_20250305", "name": "web_search", "max_uses": 5}` (lines 419-423, 463-467); `_MAX_SEARCH_USES = 5` constant defined |
| 6 | Calibrator synthesizes bear + bull into calibrated probability within ±10pp of fair value | VERIFIED | `_parse_calibrator_response` clamps `calibrator_adjustment` to `[-_CAL_ADJ_MAX, +_CAL_ADJ_MAX]` where `_CAL_ADJ_MAX = 0.10`; `calibrated_prob = clamp(fv_result.fair_value + cal_result["calibrator_adjustment"], 0.05, 0.95)` (line 934); calibrator has no web search tool |
| 7 | Confidence rating derived from disagreement score: <15pp=HIGH, 15-30pp=MEDIUM, >30pp=LOW | VERIFIED | `compute_confidence()` implements exact thresholds using `_DISAGREEMENT_HIGH = 0.15` and `_DISAGREEMENT_LOW = 0.30`; 7 tests cover all branches including exact boundary values |
| 8 | Recommendation computed deterministically in Python: LOW->SKIP, MEDIUM+5pp->TRADE(half), HIGH+3pp->TRADE(normal) | VERIFIED | `compute_recommendation()` is pure Python with `_HIGH_EDGE_THRESHOLD = 0.03` and `_MEDIUM_EDGE_THRESHOLD = 0.05`; 10 tests cover all 6 branches |
| 9 | run_debate orchestrates bear+bull in parallel then calibrator sequentially | VERIFIED | `asyncio.gather(_safe_bear(), _safe_bull())` at line 915; calibrator called sequentially after gather at line 930 |
| 10 | DebateResult includes per-agent usage and total_cost_usd | VERIFIED | `DebateResult` has `bear_usage`, `bull_usage`, `calibrator_usage` (all `AgentUsage`) and `total_cost_usd: float`; assembled in `run_debate` lines 941-966; `test_debate_result_total_cost_equals_sum` confirms summation |

**Score:** 10/10 truths verified

---

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `scout/debate.py` | AgentUsage, BearCase, BullCase, DebateResult dataclasses; agent functions; calibrator; orchestrator; CLI | VERIFIED | 1,105 lines; all classes and functions present and substantive; no stubs or placeholders |
| `tests/test_debate.py` | Unit tests for all parsing, clamping, recommendation logic, cost tracking | VERIFIED | 71 tests across 9 test classes; all 71 pass in 0.53s |

---

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `scout/debate.py` | `scout/context_engine.py` | `from scout.context_engine import _extract_json` | WIRED | Line 31: direct import; used in `_parse_bear_response`, `_parse_bull_response`, `_parse_calibrator_response` |
| `scout/debate.py` | `anthropic` | `anthropic.Anthropic()` sync client | WIRED | Line 29: `import anthropic`; instantiated in `_run_bear`, `_run_bull`, `_run_calibrator` inner functions |
| `scout/debate.py::run_debate` | `scout/debate.py::_run_bear, _run_bull` | `asyncio.gather` | WIRED | Line 915: `(bear, bear_usage), (bull, bull_usage) = await asyncio.gather(_safe_bear(), _safe_bull())` |
| `scout/debate.py::run_debate` | `scout/context_engine.py::generate_context_report` | lazy import and call | WIRED | Lines 876-882: `from scout.context_engine import generate_context_report` called when context is None |
| `scout/debate.py::run_debate` | `scout/fair_value.py::compute_fair_value` | lazy import and call | WIRED | Lines 877-890: `from scout.fair_value import compute_fair_value` called when fv_result is None |
| `scout/debate.py::compute_recommendation` | DebateResult fields | deterministic Python, not LLM | WIRED | `def compute_recommendation` at line 564; pure Python with thresholds; called in `run_debate` at line 938 |
| `scout/debate.py::run_debate` | AgentUsage | bear/bull/calibrator usage assembled into DebateResult | WIRED | Lines 941-966: all three usages assembled; `total_cost_usd` summed from all three |

---

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|------------|-------------|--------|----------|
| DBT-01 | 18-01-PLAN.md | User receives a bear case (failure argument, key risk factors) from Opus-powered skeptical agent with web search | SATISFIED | `BearCase` dataclass with `risk_factors`, `failure_argument`, `estimated_failure_prob`, `bear_summary`; `_run_bear` uses Opus + web search (max 5 uses); `_parse_bear_response` validates all fields |
| DBT-02 | 18-01-PLAN.md | User receives a bull case (success argument, key success factors) from Opus-powered optimistic agent with web search | SATISFIED | `BullCase` dataclass with `success_factors`, `success_argument`, `estimated_success_prob`, `bull_summary`; `_run_bull` uses Opus + web search (max 5 uses); `_parse_bull_response` validates all fields |
| DBT-03 | 18-02-PLAN.md | User receives a calibrated probability from neutral calibrator that synthesizes bear + bull cases within ±10pp of Phase 16 fair value | SATISFIED | `_run_calibrator` (no web search, pure synthesis); `calibrated_prob = clamp(fair_value + cal_adj, 0.05, 0.95)` where `cal_adj` clamped to [-0.10, +0.10]; `extraordinary_flag` preserved but never auto-overrides clamp |
| DBT-04 | 18-02-PLAN.md | User receives confidence rating (HIGH/MEDIUM/LOW) and recommendation (BUY_YES/BUY_NO/SKIP) with LOW confidence always -> SKIP | SATISFIED | `compute_confidence` maps disagreement_score to HIGH/MEDIUM/LOW; `compute_recommendation` enforces LOW -> SKIP; 10 recommendation tests + 7 confidence tests all pass |

All 4 phase requirements (DBT-01, DBT-02, DBT-03, DBT-04) are SATISFIED. No orphaned requirements found — REQUIREMENTS.md traceability table lists all four as Phase 18 / Complete.

---

### Anti-Patterns Found

No anti-patterns detected. Grep for TODO, FIXME, XXX, HACK, placeholder, return null, return [], return {} returned zero matches in `scout/debate.py` and `tests/test_debate.py`.

---

### Human Verification Required

#### 1. Live CLI End-to-End Run

**Test:** Run `py -m scout.debate <valid_polymarket_condition_id>` with a real Anthropic API key
**Expected:** Rich panel appears with market question, price, numbered bear risk factors, bear summary, numbered bull success factors, bull summary, calibrated probability, edge (pp), disagreement score, confidence level (color-coded), recommendation (color-coded), sizing tier, extraordinary evidence section (if flagged), and per-agent cost breakdown with totals
**Why human:** Requires live API key, real condition_id, network access; Rich console formatting cannot be verified without visual inspection

---

### Gaps Summary

None. All automated checks passed. The phase goal is fully achieved in the codebase.

The three-agent pipeline is complete and wired:
- Bear and Bull run in parallel via `asyncio.gather`, each using Opus with web search (max 5 uses), with no fair-value anchoring in their prompts
- Calibrator runs sequentially after both complete, with bounded ±10pp adjustment from Phase 16 fair value, no web search
- `compute_confidence` and `compute_recommendation` are deterministic Python, not LLM-computed
- `DebateResult` carries full per-agent usage tracking (`bear_usage`, `bull_usage`, `calibrator_usage`, `total_cost_usd`)
- Graceful degradation on agent failure forces LOW confidence with zero-cost `AgentUsage`
- CLI (`py -m scout.debate`) runs the full chain with Rich output including cost breakdown
- 71 unit tests pass in 0.53s with no real API calls

---

_Verified: 2026-03-31T18:00:00Z_
_Verifier: Claude (gsd-verifier)_
