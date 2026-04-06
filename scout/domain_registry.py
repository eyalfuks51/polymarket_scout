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
        "This is a politics and geopolitics prediction market. "
        "Apply domain expertise in electoral systems, legislative procedures, "
        "and geopolitical dynamics when evaluating resolution likelihood."
    ),
    context_focus_areas=[
        "Polls and polling methodology: recent polling averages, trend direction, "
        "likely voter vs registered voter screens, house effects, pollster ratings.",
        "Fundraising and financial signals: Q-on-Q fundraising trajectory, "
        "cash-on-hand vs burn rate, small-dollar donor velocity as enthusiasm proxy.",
        "Procedural stage: where is this in the legislative or electoral process -- "
        "introduced, committee markup, floor vote, primary, general, runoff, or certification.",
        "Institutional factors: party leadership positions, whip count estimates, "
        "committee chair stance, constitutional constraints, and veto or filibuster threat.",
        "Comparable elections and votes: historical analogues with similar procedural stage, "
        "partisan composition, electoral environment, and base rate outcomes.",
        "Opposition signals and coalition fragility: visible defections, cross-party "
        "dissent, primary challenges, and interest group opposition intensity.",
        "Timeline and calendar risks: upcoming deadlines, lame-duck windows, court "
        "injunction possibilities, recess schedules, and election calendar compression.",
    ],
    bear_domain_guidance=(
        "Focus on procedural friction and kill points: filibuster threats, committee "
        "bottlenecks, veto threats, and conference committee collapse are the most common "
        "reasons bills and nominations fail. "
        "Identify opposition signals: party discipline breakdowns, public defection counts, "
        "whip count shortfalls, and interest group opposition campaigns. "
        "Weight timeline risks heavily: lame-duck periods compress deal space, election "
        "calendar deadlines create artificial urgency that collapses negotiations, and court "
        "delays can render outcomes moot. "
        "For elections, highlight structural disadvantages: unfavorable maps, registration "
        "gaps, turnout model risks, and late-breaking scandal potential."
    ),
    bull_domain_guidance=(
        "Focus on coalition strength signals: confirmed whip counts, co-sponsor lists, "
        "cross-party endorsements, and party leadership scheduling decisions indicate "
        "genuine momentum that is hard to fake. "
        "Identify procedural momentum: committee passage, cloture vote success, leadership "
        "floor scheduling, and conference agreement are sequential gates -- each passed gate "
        "raises conditional probability of final passage significantly. "
        "Weight external pressure: a strong polling mandate, fundraising surge, aligned "
        "media cycle, and interest group coalition convergence reduce the cost of yes votes. "
        "Cite historical success rates for this procedural stage and partisan composition -- "
        "bills that clear committee in a unified government pass at high rates."
    ),
    calibrator_domain_guidance=(
        "Weight procedural stage heavily in your synthesis: a bill in committee and a bill "
        "on the floor of both chambers are structurally different situations with very "
        "different base rates, so anchor your probability to the current stage. "
        "Distinguish elections from legislation: elections have polling-driven base rates "
        "and turnout mechanics; bills have procedural gate sequences and vote-count dynamics "
        "-- apply the appropriate friction model and do not conflate them. "
        "Analyze partisan composition: unified vs divided government, majority margin size, "
        "and leadership cohesion are the primary structural variables that set the range "
        "within which fundamentals play out."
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
