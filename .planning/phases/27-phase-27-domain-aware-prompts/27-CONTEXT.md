# Phase 27: Domain-Aware Prompts — Context

**Gathered:** 2026-04-06
**Status:** Ready for planning
**Source:** User inline specification

<domain>
## Phase Boundary

Two deliverables:
1. Enrich the politics domain profile with substantive, expert-level guidance strings
2. Per-category performance tracking in scan output + base-rates display

</domain>

<decisions>
## Implementation Decisions

### Plan 27.1 — Enrich Politics Profile Prompts

Replace current placeholder-level guidance strings in `scout/domain_registry.py` with deep, specific domain expertise:

**Context engine (`context_system_prompt` / `context_focus_areas`):**
- Polling aggregates + trends (averages, trajectory, likely voter screens)
- Procedural stage/timeline with exact stage names
- Partisan composition with specific numerical thresholds
- Historical precedent with base rates at this stage
- Executive signals (veto threat, signing statements, agency posture)
- External pressure vectors (interest groups, media cycle, constituency pressure)

**Bear agent (`bear_domain_guidance`):**
- Historical fail rates at current procedural stage (quantified where possible)
- Specific kill points: filibuster threshold (60 votes), committee chair block, discharge petition requirements
- Opposition mobilization signals: public whip count shortfalls, defection announcements
- Timeline risks: lame-duck compression, election calendar, court injunction windows
- Reversion-to-mean check: status quo survives most procedural challenges

**Bull agent (`bull_domain_guidance`):**
- Co-sponsor count + bipartisan support as leading indicator
- Procedural momentum: cleared harder hurdles (committee, cloture) = conditional probability jump
- Leadership commitment signals: scheduling decisions, floor time allocation
- Historical success rate at this specific procedural stage
- External tailwinds: polling mandate, unified constituency pressure, aligned media cycle

**Calibrator (`calibrator_domain_guidance`):**
- Weight procedural stage heavily — anchor probability to stage-specific base rate first
- Distinguish: elections (polling-driven) vs legislation (procedural gate sequence) vs executive action (unilateral with legal risk)
- Check for bear/bull anchoring against market price — neither agent should be anchored
- Time remaining vs steps remaining: map remaining gates to time available

**Also in Plan 27.1:**
- Add `scout domain show <name>` CLI command to preview what prompts would be injected (debug tool)
- This is a read-only diagnostic command showing the profile fields that would be injected for a given domain name or category slug

### Plan 27.2 — Per-Category Performance Tracking in Scan Output

**Rich console scan summary breakdown:**
- After each scan, show per-domain breakdown table in Rich console
- Example: "politics: 8 analyzed, 3 debated, 1 BUY, avg edge 12.3pp"
- Must be additive — does not break existing scan summary

**`scout base-rates show --category` flag:**
- Check if Phase 25 already added this flag; if not, add it
- Show sample count per bucket + insufficient data warning when n < 20

</decisions>

<specifics>
## Specific Ideas

- `scout domain show <name>` should show: display_name, context_system_prompt, number of focus_areas, bear/bull/calibrator guidance (truncated to first 100 chars for preview), category_slugs count, base_rate_adjustment
- Per-category scan breakdown lives in the existing Rich console summary section — not a separate command
- `--category` flag on `scout base-rates show` should mirror the existing category calibration table already shown in Phase 25 output, or extend it with sample counts

</specifics>

<deferred>
## Deferred Ideas

- Sports domain profile (SPEC-04) — deferred until politics profile validates the pattern
- Geopolitical conflicts domain profile (SPEC-05) — same hold
- Auto-tuning domain profiles based on Brier scores (ACAL-01)

</deferred>

---

*Phase: 27-phase-27-domain-aware-prompts*
*Context gathered: 2026-04-06 via user inline specification*
