# Phase 26: Trade Quality Guards - Context

**Gathered:** 2026-04-06
**Status:** Ready for planning
**Source:** User-provided goal

<domain>
## Phase Boundary

Ensure paper trades reflect realistic execution conditions. Two guards exist from quick-10:

1. **Spread Filter** — bid/ask spread check in `scout/filters.py`. quick-10 implemented fail-open (spread=None → pass). Phase 26 **changes this to fail-closed** (spread=None → reject). The rest of the spread filter behavior is unchanged (spread > 0.08 → reject).
2. **Max Open Positions Cap** — already fully implemented by quick-10 in `scout/paper_trader.py`. MAX_OPEN_POSITIONS=20, log_buy_signal returns None when cap reached. **No changes needed here.**

</domain>

<decisions>
## Implementation Decisions

### Spread Filter — Fail-Closed Behavior
- `spread=None` (CLOB call failed / no orderbook data) → **reject** with reason "Spread data unavailable"
- Rationale: If we can't verify spread, we can't confirm realistic execution — conservative rejection
- This reverses quick-10's decision: `spread=None markets pass — data unavailable != wide spread`
- Change location: `scout/filters.py` line ~301 — `if market.spread is not None and market.spread > config.max_spread`
- New behavior: `if market.spread is None or market.spread > config.max_spread`

### Test Update Required
- `test_spread_filter_none` in `tests/test_filters.py` currently asserts spread=None **passes** — must be updated to assert **rejection** with appropriate reason string

### Max Open Positions
- Already implemented and tested (quick-10). No changes.
- Tests exist in `tests/test_paper_trader.py` lines 518+

### Claude's Discretion
- Rejection reason string for spread=None (suggest: "Spread data unavailable: CLOB call failed")
- Whether to count spread=None rejections in the filter breakdown log

</decisions>

<specifics>
## Specific References

- `scout/filters.py:301` — spread check condition to flip
- `tests/test_filters.py:501` — `test_spread_filter_none` to update
- quick-10 commit: 03c071a — full context for what was built
- STATE.md decision to update: `[quick-10]: spread=None markets pass spread filter — CLOB call failure is non-blocking`

</specifics>

<deferred>
## Deferred Ideas

- Dynamic MAX_OPEN_POSITIONS from config (not needed — hardcoded constant is fine)
- Per-category position caps (future feature, out of scope)

</deferred>

---

*Phase: 26-trade-quality-guards*
*Context gathered: 2026-04-06 via user goal*
