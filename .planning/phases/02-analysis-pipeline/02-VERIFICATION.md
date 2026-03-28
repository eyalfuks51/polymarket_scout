---
phase: 02-analysis-pipeline
verified: 2026-03-28T22:30:00Z
status: passed
score: 13/13 must-haves verified
re_verification: false
---

# Phase 02: Analysis Pipeline Verification Report

**Phase Goal:** A stateless, testable analysis pipeline that filters markets, estimates true probability via Claude using a price-blind two-phase prompt, tracks whale activity, composes a composite signal score, and evaluates markets against a configurable rules engine.
**Verified:** 2026-03-28T22:30:00Z
**Status:** PASSED
**Re-verification:** No — initial verification

---

## Goal Achievement

### Observable Truths

| #  | Truth | Status | Evidence |
|----|-------|--------|----------|
| 1  | Edge calculation returns AI probability minus market price minus taker fee | VERIFIED | `scout/analysis/edge.py` line 20: `ai_prob - market_price - TAKER_FEE`; TAKER_FEE=0.002; 5 unit tests confirm formula |
| 2  | Rules engine evaluates all rules and returns PASS with position size or FAIL with list of failures | VERIFIED | `scout/analysis/rules.py`: all 6 rule types checked without short-circuit; `RulesResult(passed, failures, position_size_usd)` returned |
| 3  | Kelly sizing is 0.25x fractional, capped at max_trade_size and max_position_pct of balance | VERIFIED | `_kelly_size` uses `f* = (p-q)/(1-q)`, multiplied by 0.25, capped at `min(max_trade_size, max_position_pct * balance)`, returns 0.0 below min_trade_size |
| 4  | export-candidates prints filtered markets as JSON to stdout | VERIFIED | `scout/cli/bridge.py`: `export_candidates` command calls `get_candidates_from_db`, outputs via `click.echo(json.dumps(...))` |
| 5  | import-recommendations reads JSON from stdin and upserts into recommendations table | VERIFIED | `import_recommendations` reads from file/stdin, calls `upsert_recommendations`; deduplication by condition_id+status=active confirmed by tests |
| 6  | Whale tracker fetches trades over $10K from Polymarket Data API for a given market | VERIFIED | `fetch_whale_trades` uses `_DATA_API_BASE="https://data-api.polymarket.com"` + `_TRADES_PATH="/trades"` with `filterType=CASH, filterAmount=int(min_trade_usd)` |
| 7  | Whale signal detects when multiple unique wallets buy in the same direction | VERIFIED | `aggregate_whale_signal` uses set deduplication on proxyWallet per direction; `aligned=True` when leading side has >= min_whale_count (default 2) unique wallets |
| 8  | Composite score combines AI edge, confidence level, and whale alignment with configurable weights | VERIFIED | `compute_composite_score` in `composite.py`: DEFAULT_WEIGHTS edge=0.5/confidence=0.3/whale=0.2; all configurable via `weights` parameter |
| 9  | Claude receives a price-blind prompt with only question, description, and hours-to-expiry | VERIFIED | Both `prompts/tier1_scan.md` and `prompts/tier2_deep.md` contain only `{question}`, `{description}`, `{hours_to_expiry}`; explicit "You have NO information about the current market price" statement |
| 10 | Claude returns structured JSON with probability (0-100), confidence, reasoning, risks, and recommended_side | VERIFIED | `ClaudeAnalysis` dataclass + `JSON_SCHEMA` enforces schema; `--json-schema` flag passed to claude CLI; `structured_output` key extracted from response |
| 11 | Markets with LOW confidence from Claude are skipped and logged | VERIFIED | Pipeline checks `analysis.confidence == "LOW"` at both Tier 1 (line 98) and Tier 2 (line 155); `upsert_recommendations` also skips LOW confidence (AI-04 redundancy) |
| 12 | Claude is instructed to search for recent news before estimating probability | VERIFIED | Both prompt templates: instruction 1 is "search the web for recent news"; `--allowedTools WebSearch` passed to claude CLI subprocess |
| 13 | subprocess.run calls are offloaded to a thread executor so the async event loop is never blocked | VERIFIED | `claude_runner.py` line 222-231: `await loop.run_in_executor(None, functools.partial(subprocess.run, ...))` confirmed; test asserts `asyncio.iscoroutinefunction(runner.invoke)` |

**Score:** 13/13 truths verified

---

### Required Artifacts

| Artifact | Provided | Status | Details |
|----------|----------|--------|---------|
| `scout/analysis/edge.py` | Edge calculation function | VERIFIED | Exports `calculate_edge`, `TAKER_FEE`; 21 lines, substantive |
| `scout/analysis/rules.py` | RulesEngine class with evaluate method and Kelly sizing | VERIFIED | Exports `RulesEngine`, `RulesResult`; 147 lines, all 6 rules implemented |
| `scout/cli/bridge.py` | Click CLI commands and importable helper functions | VERIFIED | Exports `cli`, `get_candidates_from_db`, `upsert_recommendations`; helpers defined before Click commands |
| `scout/analysis/whale.py` | Whale trade fetching and directional signal aggregation | VERIFIED | Exports `WhaleSignal`, `WhaleTracker`; async fetch + aggregate + persist + get_signal |
| `scout/analysis/composite.py` | Composite score calculation with configurable weights | VERIFIED | Exports `CompositeScore`, `compute_composite_score`, `DEFAULT_WEIGHTS`, `CONFIDENCE_MAP` |
| `scout/analysis/claude_runner.py` | Wrapper for claude CLI subprocess invocation with JSON schema | VERIFIED | Exports `ClaudeRunner`, `ClaudeAnalysis`, `JSON_SCHEMA`; async invoke via run_in_executor |
| `scout/analysis/pipeline.py` | End-to-end analysis pipeline orchestrator | VERIFIED | Exports `AnalysisPipeline`, `run_analysis`; six-step orchestration wiring all components |
| `prompts/tier1_scan.md` | Sonnet scan prompt template (price-blind) | VERIFIED | Price-blind, web search instruction, JSON schema guidance |
| `prompts/tier2_deep.md` | Opus deep analysis prompt template (price-blind) | VERIFIED | Price-blind, deeper emphasis on multi-scenario analysis |
| `tests/test_edge.py` | Edge calculation unit tests | VERIFIED | 5 tests covering positive, negative, zero, conversion, large-edge cases |
| `tests/test_rules.py` | Rules engine unit tests with Kelly sizing | VERIFIED | 25 tests covering all 6 rule types, multi-failure accumulation, Kelly sizing and caps |
| `tests/test_bridge.py` | CLI bridge integration tests | VERIFIED | 16 tests covering helpers + CLI runner, deduplication, LOW confidence skip |
| `tests/test_whale.py` | Whale tracker unit tests with mocked HTTP | VERIFIED | 15 tests covering alignment, old-trade filtering, request params, persistence |
| `tests/test_composite.py` | Composite score unit tests | VERIFIED | 22 tests covering each component, weighted totals, custom weights |
| `tests/test_claude_runner.py` | Claude runner unit tests with mocked subprocess | VERIFIED | 23 tests covering construction, render/sanitize, async checks, invoke paths |
| `tests/test_pipeline.py` | Pipeline integration tests with mocked Claude and whale tracker | VERIFIED | 10 tests covering happy path, Tier 1/2 filtering, max_tier2 guard, bridge import |

---

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `scout/analysis/rules.py` | `scout/config.py` | `RulesConfig` import | WIRED | Line 7: `from scout.config import RulesConfig` |
| `scout/cli/bridge.py` | `scout/db/engine.py` | `get_session` for DB access | WIRED | Line 17: `from scout.db.engine import get_session` |
| `scout/cli/bridge.py` | `scout/db/models.py` | MarketRow, RecommendationRow queries | WIRED | Line 18: `from scout.db.models import MarketRow, MarketSnapshotRow, RecommendationRow` |
| `scout/analysis/whale.py` | `https://data-api.polymarket.com/trades` | httpx async GET with filterType=CASH | WIRED | `_DATA_API_BASE + _TRADES_PATH` combine to correct URL; params include `filterType=CASH, filterAmount` |
| `scout/analysis/whale.py` | `scout/db/models.py` | `WhaleTradeRow` for persisting whale trades | WIRED | Line 13: `from scout.db.models import WhaleTradeRow`; used in `persist_whale_trades` |
| `scout/analysis/composite.py` | `scout/analysis/whale.py` | `WhaleSignal` dataclass import | WIRED | Line 7: `from scout.analysis.whale import WhaleSignal` |
| `scout/analysis/claude_runner.py` | claude CLI | subprocess.run via asyncio.run_in_executor | WIRED | Lines 222-231: `await loop.run_in_executor(None, functools.partial(subprocess.run, cmd, ...))` |
| `scout/analysis/pipeline.py` | `scout/analysis/claude_runner.py` | ClaudeRunner for Tier 1 and Tier 2 | WIRED | Line 19: `from scout.analysis.claude_runner import ClaudeRunner` |
| `scout/analysis/pipeline.py` | `scout/analysis/edge.py` | `calculate_edge` after Claude returns probability | WIRED | Line 21: `from scout.analysis.edge import calculate_edge`; called at lines 104 and 167 |
| `scout/analysis/pipeline.py` | `scout/analysis/whale.py` | `WhaleTracker` for whale signal per market | WIRED | Line 23: `from scout.analysis.whale import WhaleTracker` |
| `scout/analysis/pipeline.py` | `scout/analysis/composite.py` | `compute_composite_score` combining AI + whale signals | WIRED | Line 20: `from scout.analysis.composite import compute_composite_score`; called at line 219 |
| `scout/analysis/pipeline.py` | `scout/analysis/rules.py` | `RulesEngine` for final pass/fail evaluation | WIRED | Line 22: `from scout.analysis.rules import RulesEngine`; called at line 246 |
| `scout/analysis/pipeline.py` | `scout/cli/bridge.py` | `get_candidates_from_db` and `upsert_recommendations` helpers | WIRED | Line 24: `from scout.cli.bridge import get_candidates_from_db, upsert_recommendations`; both called in `run_analysis` |

---

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|-------------|-------------|--------|----------|
| AI-01 | 02-03 | Price-blind two-phase prompt; estimate probability before comparing to market price | SATISFIED | Both prompt templates omit price; `render_prompt` sanitizes price-like patterns; Tier 2 receives independent prompt with no Tier 1 context |
| AI-02 | 02-03 | Claude returns structured JSON: probability, confidence, reasoning, risks, recommended_side | SATISFIED | `JSON_SCHEMA` enforces all 5 fields; `--json-schema` flag passed to claude CLI; `ClaudeAnalysis` dataclass maps the output |
| AI-03 | 02-01 | Edge = AI probability minus market price, accounting for 0.1-0.2% taker fees | SATISFIED | `calculate_edge` uses `TAKER_FEE = 0.002`; formula: `ai_pct/100 - market_price - TAKER_FEE` |
| AI-04 | 02-01, 02-03 | System skips markets where Claude returns LOW confidence | SATISFIED | Pipeline filters LOW at Tier 1 (line 98) and Tier 2 (line 155); `upsert_recommendations` also skips LOW; `RulesEngine.evaluate` fails LOW confidence |
| AI-05 | 02-03 | System enriches market context with recent news/web search before Claude analysis | SATISFIED | Prompt templates instruct Claude to "search the web for recent news"; `--allowedTools WebSearch` in claude CLI args |
| WHALE-01 | 02-02 | Track large trades ($10K+) via trade endpoints | SATISFIED | `fetch_whale_trades` calls data-api.polymarket.com/trades with `filterType=CASH, filterAmount=10000`; note: REQUIREMENTS.md says "CLOB API" but 02-RESEARCH.md documents that the correct endpoint is the Data API — the PLAN explicitly uses data-api.polymarket.com as per research |
| WHALE-02 | 02-02 | Flag markets where multiple large traders buy in the same direction | SATISFIED | `aggregate_whale_signal` counts unique wallets per direction via set deduplication; `aligned=True` when >= min_whale_count (default 2) unique wallets on one side |
| WHALE-03 | 02-02 | Composite signal score combining AI edge, confidence, and whale alignment with configurable weights | SATISFIED | `compute_composite_score` with `DEFAULT_WEIGHTS = {"edge": 0.5, "confidence": 0.3, "whale": 0.2}`; weights parameter makes them fully configurable |
| RULES-01 | 02-01 | Configurable rules via Python dataclass | SATISFIED | `RulesConfig` from Phase 1 provides all parameters; `RulesEngine.__init__` takes `config: RulesConfig`; all 8 configurable rule parameters used |
| RULES-02 | 02-01 | Rules engine returns PASS/FAIL with explanation for each rule that failed | SATISFIED | `RulesResult(passed, failures, position_size_usd)`; all failures collected (no short-circuit); each failure message identifies the specific rule and values |
| RULES-03 | 02-01 | Position size using fractional Kelly Criterion (0.25x multiplier) capped at max trade size | SATISFIED | `_kelly_size`: `f* = (p-q)/(1-q)` × 0.25 × balance, capped at `min(max_trade_size, max_position_pct × balance)` |
| RULES-04 | 02-01 | Bankroll protection: max % of balance per single trade | SATISFIED | `_kelly_size` returns 0.0 when `size < min_trade_size` (line 143); cap also enforces `max_position_pct × balance` |

---

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| `scout/cli/bridge.py` | 39 | `binary_only` parameter accepted but token filtering deferred to Phase 3; flag has no filtering effect | Info | No impact on Phase 2 goal — requirement for binary-only filtering was never in Phase 2 requirement IDs; plan explicitly noted deferral |

No blocker or warning anti-patterns found. Lint check (`ruff check scout/analysis/ scout/cli/`) passes with zero errors.

---

### Human Verification Required

None. All observable behaviors are verifiable programmatically via the test suite (117 tests passing). The actual Claude CLI invocation behavior at runtime cannot be verified without a running claude CLI, but the subprocess wiring, JSON schema enforcement, and error handling are all covered by mocked subprocess tests.

---

### Test Suite Results

```
117 passed, 3 warnings in 3.75s
```

Warnings are `DeprecationWarning: asyncio.iscoroutinefunction` in Python 3.14+ — cosmetic only, no functional impact.

Test file breakdown:
- `test_edge.py`: 5 tests — PASS
- `test_rules.py`: 25 tests — PASS
- `test_bridge.py`: 16 tests — PASS
- `test_whale.py`: 15 tests — PASS
- `test_composite.py`: 22 tests — PASS
- `test_claude_runner.py`: 23 tests — PASS
- `test_pipeline.py`: 10 tests — PASS (includes bridge-import verification test)

---

### Gaps Summary

No gaps. All 13 observable truths are verified, all 16 artifacts are substantive and wired, all 13 key links are confirmed in the codebase, and all 12 requirement IDs are satisfied with evidence.

The one informational note (binary_only flag not yet filtering) was explicitly deferred by the implementer to Phase 3 and does not affect any Phase 2 requirement ID.

---

_Verified: 2026-03-28T22:30:00Z_
_Verifier: Claude (gsd-verifier)_
