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
    context_system_prompt="[placeholder -- Phase 23]",
    context_focus_areas=[],
    bear_domain_guidance="[placeholder -- Phase 23]",
    bull_domain_guidance="[placeholder -- Phase 23]",
    calibrator_domain_guidance="[placeholder -- Phase 23]",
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
