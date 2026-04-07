---
phase: 27-phase-27-domain-aware-prompts
verified: 2026-04-07T00:00:00Z
status: human_needed
score: 7/7 must-haves verified
human_verification:
  - test: "Run `scout domain show politics` in a terminal"
    expected: "Prints structured profile preview with display_name 'Politics & Geopolitics', context_system_prompt first 300 chars, 7 numbered focus_areas, bear/bull/calibrator guidance previews, base_rate_adjustment: +0.00, category_slugs count"
    why_human: "bridge.py show_domain uses Rich Console for color output; Windows bash stdout strips ANSI. Click test runner confirmed correct output in SUMMARY but verifier cannot run Python on this environment."
  - test: "Run `scout domain show electoral-politics` in a terminal"
    expected: "Resolves to same Politics & Geopolitics profile (NOT default/generic) — no yellow warning printed"
    why_human: "Secondary name-prefix lookup logic (registered_profile.name in name) needs live execution to confirm slug resolution works as expected."
  - test: "Run `scout domain show xyz-unknown-slug` in a terminal"
    expected: "Yellow Warning: No registered profile for 'xyz-unknown-slug' — showing default (generic) profile. All guidance fields show '(empty — default profile)'"
    why_human: "Graceful fallback path requires live execution to confirm."
  - test: "Run `scout scan` (or a dry-run equivalent) that produces at least one analyzed market"
    expected: "After the main results table and the 'N markets scanned, N passed filters' summary line, a 'Domain Breakdown' Rich table appears with columns: Domain | Analyzed | Debated | BUY Signals | Avg Edge"
    why_human: "Additive display behavior requires a real scan run to confirm the breakdown table renders correctly and existing summary line is untouched."
---

# Phase 27: Domain-Aware Prompts Verification Report

**Phase Goal:** Politics domain profile has substantive expert guidance strings (not placeholders) that meaningfully steer context/bear/bull/calibrator agents; scan output shows per-domain performance breakdown; `scout domain show` CLI command enables prompt inspection
**Verified:** 2026-04-07
**Status:** human_needed (all automated checks pass; 4 items need live terminal confirmation)
**Re-verification:** No — initial verification

---

## Goal Achievement

### Observable Truths

| #  | Truth | Status | Evidence |
|----|-------|--------|---------|
| 1  | Politics profile guidance strings contain specific quantified political domain knowledge (filibuster threshold, discharge petition, procedural stage base rates) | VERIFIED | `domain_registry.py` lines 62-64: "filibuster threshold (60 Senate votes)", "discharge petition requirement (218 House signatures)"; line 81: "Senate cloture in divided government fails ~77% of attempts"; 9 total matches for key phrases |
| 2  | `scout domain show politics` prints structured preview of all profile fields | VERIFIED (human confirm) | `show_domain` function at bridge.py:739 prints display_name, name, base_rate_adjustment, category_slugs count, context_system_prompt (300-char preview), 7 numbered focus_areas, bear/bull/calibrator guidance previews. Code substantively implemented, needs live run to confirm output |
| 3  | `scout domain show electoral-politics` resolves to politics profile | VERIFIED (human confirm) | bridge.py:758-766 implements secondary lookup: after slug lookup returns default, iterates `_REGISTRY.values()`, checks `registered_profile.name in name` — "politics" in "electoral-politics" is True, so returns `_POLITICS_PROFILE`. Logic is substantive but needs live confirmation |
| 4  | `scout domain show unknown-slug` prints graceful default warning | VERIFIED (human confirm) | bridge.py:768-772: when profile.name == "default" and name not in ("default", "general"), prints yellow Warning message. Logic correct but needs live confirmation |
| 5  | After a `scout scan` run, a per-domain breakdown table prints below the main results table | VERIFIED (human confirm) | bridge.py:578-585: `analyzed_count > 0` guard, `_build_domain_breakdown(reports)` called, `console.print(domain_table)` inserted after existing summary line, before `if dry_run:` block. Needs live scan to confirm end-to-end rendering |
| 6  | Breakdown shows Domain, Analyzed, Debated, BUY signals, Avg edge columns | VERIFIED | `_build_domain_breakdown` at bridge.py:413-479 adds exactly 5 columns: "Domain", "Analyzed", "Debated", "BUY Signals", "Avg Edge". Title is "Domain Breakdown". |
| 7  | Existing scan summary ("N markets scanned, N passed filters") is unchanged | VERIFIED | bridge.py:573-576: original `console.print(f"[dim]{len(reports)} markets scanned, {passed} passed filters[/dim]")` is intact. Breakdown table inserted AFTER this line at 578-585, not replacing it. |

**Score:** 7/7 truths verified (4 need live terminal confirmation for UX behavior)

---

## Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `scout/domain_registry.py` | Enriched `_POLITICS_PROFILE` with expert-level guidance strings | VERIFIED | All 4 guidance fields populated with substantive content: context_system_prompt (241 chars), 7 context_focus_areas with procedural detail, bear_domain_guidance (~770 chars), bull_domain_guidance (~760 chars), calibrator_domain_guidance (~820 chars). Contains "filibuster", "60", "discharge petition", "~77%", "218 signatures", stage-specific base rates. No placeholder strings. |
| `scout/cli/bridge.py` | `domain_cli` group + `show_domain` command | VERIFIED | `domain_cli` Click group at line 733, `show_domain` at line 739, registered via `cli.add_command(domain_cli, "domain")` at line 806. Exports confirmed. |
| `scout/cli/bridge.py` | `_build_domain_breakdown` helper + insertion into `_scan_v2_async` | VERIFIED | Helper at lines 413-479. Render call at lines 578-585 inside `_scan_v2_async`. Title "Domain Breakdown" present at line 454. |

---

## Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `bridge.py domain_cli` | `scout/domain_registry.get_domain_profile` | `get_domain_profile(name)` + secondary registry slug lookup | WIRED | `show_domain` calls `get_domain_profile(name)` at line 752, then secondary lookup iterates `_REGISTRY.values()` at lines 759-766. Lazy import `from scout.domain_registry import get_domain_profile, _DEFAULT_PROFILE, _REGISTRY` at line 749 (no module-level import — matches plan success criteria). |
| `_scan_v2_async in bridge.py` | `AnalysisReport.market_data.category + fv_result + debate_result` | `_build_domain_breakdown(reports)` post-scan loop | WIRED | `_build_domain_breakdown` accesses `r.filter_result.passed`, `r.market_data.category`, `r.fv_result`, `r.debate_result.recommendation` at lines 437-451. Called from `_scan_v2_async` at line 582. Pattern "domain_breakdown" confirmed at lines 413, 582; "Domain Breakdown" at line 454. |

---

## Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|-------------|-------------|--------|---------|
| DAP-01 | 27-01-PLAN.md | Enrich politics domain profile with expert guidance strings + `scout domain show` CLI | SATISFIED | `_POLITICS_PROFILE` has quantified guidance; `show_domain` command implemented and wired |
| DAP-02 | 27-02-PLAN.md | Per-domain breakdown table in `scout scan` output | SATISFIED | `_build_domain_breakdown` helper + wired into `_scan_v2_async` |

### Requirements Traceability Gap

**ORPHANED requirement IDs:** DAP-01 and DAP-02 are referenced in both the ROADMAP.md and both PLAN frontmatter fields but **do not appear anywhere in `.planning/REQUIREMENTS.md`**. The REQUIREMENTS.md traceability table ends at Phase 25/CALS-04. No DAP-* entries exist in the file.

This means the formal requirements contract was never updated to include these two requirement IDs. The work was done and goals achieved, but REQUIREMENTS.md is out of sync with what was planned and delivered. This is a documentation gap, not a functional gap — the implementation satisfies what the PLANs specify. It should be corrected to keep REQUIREMENTS.md as an accurate contract.

---

## Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| `scout/cli/bridge.py` | 54 | `"Currently a placeholder — token filtering"` in docstring comment | Info | Pre-existing comment in an unrelated function (`_get_candidate_markets`); not introduced by Phase 27; not in any Phase 27 modified code path |

No blockers found. The single "placeholder" match is a pre-existing docstring comment in a different function unrelated to Phase 27 changes.

---

## Human Verification Required

### 1. `scout domain show politics` output

**Test:** Run `scout domain show politics` (or `python -m scout.cli.bridge domain show politics`) in a terminal with the virtualenv active.
**Expected:** Structured output showing display_name "Politics & Geopolitics", name "politics", base_rate_adjustment "+0.00", category_slugs count, context_system_prompt first 300 chars (starting with "This is a politics and geopolitics..."), 7 numbered focus_areas, bear/bull/calibrator guidance previews (300 chars each).
**Why human:** Rich Console output relies on terminal ANSI rendering; Windows bash stdout drops color codes. Python execution was not available in this verification environment.

### 2. `scout domain show electoral-politics` resolves to politics profile

**Test:** Run `scout domain show electoral-politics` in a terminal.
**Expected:** Same output as "politics" — display_name "Politics & Geopolitics", NO yellow warning printed.
**Why human:** Secondary name-prefix lookup (`registered_profile.name in name`) needs live execution to confirm the logic path executes and "electoral-politics" is correctly resolved.

### 3. `scout domain show xyz-unknown-slug` graceful fallback

**Test:** Run `scout domain show xyz-unknown-slug` in a terminal.
**Expected:** Yellow warning line: "Warning: No registered profile for 'xyz-unknown-slug' — showing default (generic) profile." followed by all guidance fields showing "(empty — default profile)".
**Why human:** Graceful fallback path correctness needs live confirmation.

### 4. Per-domain breakdown in `scout scan`

**Test:** Run `scout scan --dry-run` (or equivalent that reaches the analysis stage with at least one analyzed market). Inspect console output after the main scan table.
**Expected:** A "Domain Breakdown" Rich table appears below the existing "N markets scanned, N passed filters" summary line. Table has 5 columns: Domain, Analyzed, Debated, BUY Signals, Avg Edge. The original summary line is unchanged.
**Why human:** End-to-end rendering of the breakdown table requires a live scan run with real or mock market data reaching the FV analysis stage.

---

## Gaps Summary

No functional gaps found. All code artifacts exist, are substantive, and are wired correctly:

- `_POLITICS_PROFILE` in `domain_registry.py` contains deeply quantified expert guidance (filibuster=60 votes, discharge petition=218 signatures, cloture failure ~77%, 5-step calibration protocol, stage-specific base rates) — no placeholders.
- `domain_cli` / `show_domain` in `bridge.py` are implemented with secondary slug resolution logic, lazy imports, and graceful default fallback.
- `_build_domain_breakdown` helper is fully implemented and wired into `_scan_v2_async` with defensive try/except and `analyzed_count > 0` guard.

**Documentation gap (not a functional gap):** DAP-01 and DAP-02 requirement IDs appear in ROADMAP.md and PLAN frontmatter but are absent from REQUIREMENTS.md. The traceability table in REQUIREMENTS.md does not cover Phase 27. This should be corrected but does not block the phase.

Human verification is requested only to confirm terminal output renders correctly (Rich console color/formatting) and that the secondary slug resolution path executes correctly at runtime.

---

_Verified: 2026-04-07_
_Verifier: Claude (gsd-verifier)_
