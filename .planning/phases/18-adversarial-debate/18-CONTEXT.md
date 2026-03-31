# Phase 18: Adversarial Debate - Context

**Gathered:** 2026-03-31
**Status:** Ready for planning

<domain>
## Phase Boundary

Three-agent adversarial debate (Bear/Bull/Calibrator) producing a confidence-rated recommendation that synthesizes both sides within ±10pp of the Phase 16 fair value. Agents use Opus with web search (Bear/Bull) and pure synthesis (Calibrator). Pipeline integration and Telegram alerts are Phase 19.

</domain>

<decisions>
## Implementation Decisions

### Agent Prompting Strategy
- Bear and Bull receive: market data + ContextReport (news, comparable events, resolution nuances, structural factors) — but NOT the Phase 16 fair value (avoids anchoring)
- Bear and Bull are fully independent — neither sees the other's arguments; only the Calibrator sees both
- Devil's advocate tone: system prompts instruct agents to make the STRONGEST possible case for their assigned side, be forceful and specific
- Bear/Bull both have web search enabled (max 5 uses each, matching context_engine pattern)
- Calibrator has NO web search — pure synthesis from Bear case + Bull case + ContextReport + Phase 16 fair value + base rate

### Calibrator Logic & Recommendation
- Calibrator produces a bounded adjustment from fair value: `calibrated_prob = clamp(fair_value + calibrator_adj, 0.05, 0.95)` where `calibrator_adj` in [-0.10, +0.10]
- Pipeline chain: `base_rate + context_adj (±10pp) → fair_value + calibrator_adj (±10pp) → calibrated_prob` — max total shift from base_rate is ±20pp
- Confidence based on argument agreement:
  - HIGH: Bear/Bull agree on facts, disagree only on interpretation
  - MEDIUM: Genuine factual disagreement or high uncertainty on key driver
  - LOW: Contradictory evidence, ambiguous resolution, or insufficient info → always SKIP
- Quantitative signal: `disagreement_score = abs(bear_estimated_failure_prob - bull_estimated_success_prob)` — <15pp = HIGH, 15-30pp = MEDIUM, >30pp = LOW
- Extraordinary evidence: flag but don't override ±10pp clamp — `extraordinary_flag: bool`, `extraordinary_reasoning: str`, `raw_adjustment: float` (pre-clamp) surfaced to user but system never auto-overrides
- Recommendation computed deterministically in Python, NOT by LLM:
  - LOW confidence → SKIP
  - MEDIUM + edge >= 5pp → TRADE (half size)
  - HIGH + edge >= 3pp → TRADE (normal size)
  - Otherwise → SKIP
- Recommendation includes sizing tier (not binary TRADE/SKIP)

### Agent Execution Flow
- Bear and Bull run in parallel via `asyncio.gather()` — halves wall-clock time
- Each agent uses `asyncio.to_thread` wrapping sync `anthropic.Anthropic()` client (same pattern as context_engine.py)
- On API failure: degrade gracefully — if one agent fails (after 1 retry), run Calibrator with only one side, forced LOW confidence
- Per-agent token/cost tracking in DebateResult: bear usage, bull usage, calibrator usage, total_cost_usd
- Single module: `scout/debate.py` with BearCase/BullCase/DebateResult dataclasses, internal agent functions, public `run_debate()` orchestrator, `compute_recommendation()`, CLI entry point

### Claude's Discretion
- Exact system prompt wording for Bear/Bull/Calibrator agents
- JSON output schema structure for each agent
- `_extract_json()` reuse vs import from context_engine
- Error retry backoff timing
- CLI output formatting (Rich panels vs plain text)

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `scout/context_engine.py`: Anthropic SDK pattern (sync client in asyncio.to_thread), web search tool config, `_extract_json()` helper, JSON-in-system-prompt pattern, `_parse_response()` for extracting text blocks
- `scout/context_engine.py::ContextReport`: Upstream dataclass that feeds into debate — news_summary, comparable_events, resolution_nuances, structural_factors, llm_adjustment
- `scout/fair_value.py::FairValueResult`: Contains fair_value, base_rate, edge, edge_sufficient — Calibrator needs fair_value and base_rate
- `scout/fair_value.py::compute_fair_value()`: Edge calculation pattern to mirror for calibrated_prob edge

### Established Patterns
- `@dataclass` for all v2.0 internal types (not Pydantic)
- `asyncio.to_thread` for wrapping sync Anthropic SDK calls
- JSON output enforced via system prompt with explicit schema
- Defense-in-depth clamping (LLM output + Python validation)
- `_MODEL` constant at module top for model string
- CLI entry via `if __name__ == "__main__"` with argparse

### Integration Points
- Input: `MarketData` from `scout/market_data.py`, `ContextReport` from `scout/context_engine.py`, `FairValueResult` from `scout/fair_value.py`
- Output: `DebateResult` consumed by Phase 19 pipeline (`scout.py`)
- CLI: `py -m scout.debate <condition_id>` runs full chain (fetch market → context → fair value → debate)
- Model: `claude-opus-4-20250514` for all three agents

</code_context>

<specifics>
## Specific Ideas

- Bear/Bull should each output 3-5 specific risk/success factors (per roadmap success criteria: 200-400 words each)
- Disagreement score as quantitative input to confidence: `abs(bear_failure_prob - bull_success_prob)` with thresholds at 15pp and 30pp
- Confidence-tiered sizing replaces binary TRADE/SKIP: MEDIUM gets half-Kelly, HIGH gets quarter-Kelly (normal)
- One-line bear/bull summaries needed for Phase 19 Telegram alerts — include in DebateResult

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope

</deferred>

---

*Phase: 18-adversarial-debate*
*Context gathered: 2026-03-31*
