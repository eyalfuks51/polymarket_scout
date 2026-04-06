"""Domain profile registry for Polymarket category slug-to-profile lookup.

Provides the typed DomainProfile dataclass contract (DOM-01) and a slug-based
registry function (DOM-02, DOM-03). Phase 23 fills concrete guidance strings;
Phase 24 wires the profiles into the pipeline.
"""
from __future__ import annotations

from dataclasses import dataclass

from scout.filters import POLITICS_CATEGORIES


@dataclass
class DomainProfile:
    """Typed contract for a domain-specific analysis profile.

    Consumed by context_engine (context_system_prompt, context_focus_areas)
    and debate agents (bear/bull/calibrator_domain_guidance).
    Phase 23 populates concrete guidance strings; Phase 24 wires into pipeline.
    """

    name: str
    display_name: str
    context_system_prompt: str
    context_focus_areas: list[str]
    bear_domain_guidance: str
    bull_domain_guidance: str
    calibrator_domain_guidance: str
    category_slugs: frozenset[str]
    base_rate_adjustment: float


# ---------------------------------------------------------------------------
# Profile instances -- Phase 23 replaces stub strings with real content
# ---------------------------------------------------------------------------

_POLITICS_PROFILE = DomainProfile(
    name="politics",
    display_name="Politics & Geopolitics",
    context_system_prompt=(
        "This is a politics and geopolitics prediction market. You are analyzing it as a "
        "domain expert with deep knowledge of electoral systems, legislative procedures, "
        "executive action, and geopolitical dynamics. Anchor your analysis to stage-specific "
        "base rates: most legislative proposals die in committee; bills that clear cloture "
        "pass at >80%; electoral polling averages within 2 weeks of election day have ~3pp "
        "RMSE. Apply this prior strongly unless exceptional evidence overrides it."
    ),
    context_focus_areas=[
        "Polling aggregates and trends: current RealClearPolitics/FiveThirtyEight averages, "
        "trajectory over last 30 days, likely-voter vs registered-voter gap, house-effect "
        "adjustments, pollster rating (A/B/C). For ballot measures: support vs oppose spread "
        "and undecided share.",
        "Fundraising and financial signals: Q-on-Q fundraising trajectory, cash-on-hand vs "
        "burn rate, small-dollar donor velocity as enthusiasm proxy, outside-group spending "
        "ratios. A 2:1 cash-on-hand lead predicts victory ~65% of open-seat races.",
        "Procedural stage and gate sequence: identify the exact current stage -- bill "
        "introduced / referred to committee / committee markup / floor vote scheduled / "
        "cloture filed / conference / enrolled / signed -- and retrieve the historical "
        "passage rate for bills at this stage in this congressional session type "
        "(unified/divided).",
        "Institutional factors and kill points: filibuster threshold (60 Senate votes), "
        "committee chair blocking power, discharge petition requirement (218 House "
        "signatures), veto override threshold (2/3 both chambers), confirmation majority "
        "(simple vs 60-vote). Name the current chair and their stated position.",
        "Comparable elections and legislative votes: cite analogues with matching procedural "
        "stage, partisan composition, electoral environment, and approximate historical base "
        "rate (e.g., 'Senate cloture in divided government -- historically 23% pass rate').",
        "Opposition signals and coalition fragility: named defections, public whip count "
        "shortfalls vs threshold, cross-party dissent counts, intensity of interest group "
        "opposition (scored ads/lobbying spend), primary challenge threats to persuadable "
        "members.",
        "Timeline and calendar risks: days to deadline, lame-duck window compression "
        "(Dec 31 hard stop), court injunction windows for executive actions, recess "
        "schedules, election calendar crowding. Flag if fewer than 10 legislative days "
        "remain.",
    ],
    bear_domain_guidance=(
        "Build the bear case around quantified procedural friction and named kill points. "
        "Lead with the specific gate this market must clear and its historical failure rate "
        "(e.g., 'Senate cloture in divided government fails ~77% of attempts'). Enumerate "
        "kill points in order of likely impact: filibuster threshold (needs 60 Senate votes "
        "-- how far is current whip count?), committee chair blocking (single-member veto), "
        "discharge petition (218 signatures required -- current count?), veto threat "
        "(identify if President has issued a Statement of Administration Policy against). "
        "For elections: cite structural disadvantages -- partisan registration gaps (exact "
        "pp), historical map performance at this partisan lean, turnout model risks, and any "
        "late-breaking event (scandal, economic shock) that moved polling. Quantify "
        "opposition mobilization: named defections with their ideological distance from "
        "threshold, interest group opposition spend, and public whip count shortfall. "
        "Emphasize timeline compression: lame-duck periods reduce deal space by ~40%; "
        "election calendar creates artificial urgency that collapses coalition negotiations. "
        "Apply reversion-to-mean: status quo survives 70%+ of contested legislative "
        "proposals."
    ),
    bull_domain_guidance=(
        "Build the bull case around confirmed momentum signals that are hard to fake. Lead "
        "with coalition evidence: named co-sponsors beyond the sponsor (count vs threshold), "
        "bipartisan signatories, leadership scheduling decisions (floor time reserved = "
        "strong signal). Cite sequential gate clearance: committee passage raises final "
        "passage probability by ~3x; successful cloture vote raises passage probability to "
        ">85% historically. Identify external pressure convergence: polling mandate (>60% "
        "support moves persuadable members), aligned interest group coalition, fundraising "
        "surge correlating with issue salience. For elections: cite structural advantages -- "
        "registration lead, early vote returns vs model, ground operation spending "
        "differential, candidate fundraising dominance (>2:1 cash-on-hand correlates with "
        "+4pp in open seats). Quote historical base rates at this exact procedural stage in "
        "comparable partisan environments. Note any extraordinary tailwinds: co-partisan "
        "trifecta, expiring must-pass vehicle creating attachment opportunity, electoral "
        "mandate framing by leadership."
    ),
    calibrator_domain_guidance=(
        "Synthesize by anchoring first to stage-specific base rate, then adjusting for "
        "named evidence. Step 1: identify market type -- election (polling-driven), "
        "legislation (procedural gate sequence), or executive action (unilateral with legal "
        "risk) -- and retrieve the appropriate prior. Step 2: for legislation, map remaining "
        "gates to available time; if fewer gates than calendar days, probability is "
        "mechanically constrained upward; if more gates than days, it is mechanically "
        "constrained downward. Step 3: check for bear/bull anchoring against market price "
        "-- if both agents converged near market price, that is anchoring bias, not "
        "independent analysis; weight arguments that diverge from market price more "
        "carefully. Step 4: for elections, run a 'polling average says X, fundamentals say "
        "Y, weight 70/30 two weeks out, 90/10 one week out' check. Step 5: apply partisan "
        "composition correction -- unified government vs divided government changes base "
        "rate by ~15-20pp for comparable legislation. Flag extraordinary_flag only when a "
        "named event (leadership deal announcement, whip count crossing threshold) shifts "
        "the stage-specific prior by >15pp."
    ),
    category_slugs=POLITICS_CATEGORIES,
    base_rate_adjustment=0.0,
)

_DEFAULT_PROFILE = DomainProfile(
    name="default",
    display_name="General",
    context_system_prompt="",
    context_focus_areas=[],
    bear_domain_guidance="",
    bull_domain_guidance="",
    calibrator_domain_guidance="",
    category_slugs=frozenset(),
    base_rate_adjustment=0.0,
)

# ---------------------------------------------------------------------------
# Registry dict and lookup function (DOM-02, DOM-03)
# Every slug in POLITICS_CATEGORIES maps to _POLITICS_PROFILE.
# Dict is built from the profile's own category_slugs -- single source of truth.
# ---------------------------------------------------------------------------

_REGISTRY: dict[str, DomainProfile] = {
    slug: _POLITICS_PROFILE for slug in _POLITICS_PROFILE.category_slugs
}


def get_domain_profile(slug: str) -> DomainProfile:
    """Return the DomainProfile for a Polymarket category slug.

    Falls back to the default profile when the slug is not registered.
    Never raises -- unknown slugs are not an error condition.

    Args:
        slug: Polymarket category slug (e.g. "politics", "ukraine").

    Returns:
        Matching DomainProfile, or the default profile when slug not found.
    """
    return _REGISTRY.get(slug, _DEFAULT_PROFILE)
