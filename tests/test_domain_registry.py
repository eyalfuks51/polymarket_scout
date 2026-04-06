"""Tests for scout/domain_registry.py -- DOM-01, DOM-02, DOM-03."""
import dataclasses

import pytest

from scout.domain_registry import DomainProfile, _DEFAULT_PROFILE, _POLITICS_PROFILE, _REGISTRY, get_domain_profile
from scout.filters import POLITICS_CATEGORIES


class TestDomainProfileContract:
    """DOM-01: DomainProfile dataclass has all required fields."""

    def test_dataclass_not_pydantic(self):
        assert dataclasses.is_dataclass(DomainProfile)

    def test_instantiation_all_fields(self):
        dp = DomainProfile(
            name="test",
            display_name="Test Profile",
            context_system_prompt="sys prompt",
            context_focus_areas=["factor1", "factor2"],
            bear_domain_guidance="bear guidance",
            bull_domain_guidance="bull guidance",
            calibrator_domain_guidance="cal guidance",
            category_slugs=frozenset({"test-slug"}),
            base_rate_adjustment=0.05,
        )
        assert dp.name == "test"
        assert dp.base_rate_adjustment == 0.05
        assert "factor1" in dp.context_focus_areas
        assert "test-slug" in dp.category_slugs

    def test_all_nine_fields_present(self):
        required = {
            "name", "display_name", "context_system_prompt",
            "context_focus_areas", "bear_domain_guidance",
            "bull_domain_guidance", "calibrator_domain_guidance",
            "category_slugs", "base_rate_adjustment",
        }
        field_names = {f.name for f in dataclasses.fields(DomainProfile)}
        assert required == field_names


class TestGetDomainProfileLookup:
    """DOM-02: get_domain_profile returns correct profile or default."""

    def test_known_slug_politics(self):
        result = get_domain_profile("politics")
        assert result.name == "politics"

    def test_known_slug_ukraine(self):
        # Non-obvious slug -- still a POLITICS_CATEGORIES member
        result = get_domain_profile("ukraine")
        assert result.name == "politics"

    def test_known_slug_trade_war(self):
        result = get_domain_profile("trade-war")
        assert result.name == "politics"

    def test_unknown_slug_returns_default(self):
        result = get_domain_profile("unknown-slug-xyz")
        assert result.name == "default"

    def test_unknown_slug_does_not_raise(self):
        try:
            get_domain_profile("totally-made-up-slug-12345")
        except Exception as exc:  # noqa: BLE001
            pytest.fail(f"get_domain_profile raised unexpectedly: {exc}")

    def test_empty_string_returns_default(self):
        result = get_domain_profile("")
        assert result.name == "default"

    def test_returns_domain_profile_instance(self):
        assert isinstance(get_domain_profile("politics"), DomainProfile)
        assert isinstance(get_domain_profile("unknown"), DomainProfile)


class TestPoliticsSlugsExhaustive:
    """DOM-03: All POLITICS_CATEGORIES slugs resolve to politics profile."""

    def test_all_politics_slugs_resolve_to_politics(self):
        failures = [
            slug
            for slug in POLITICS_CATEGORIES
            if get_domain_profile(slug).name != "politics"
        ]
        assert not failures, (
            f"{len(failures)} slug(s) did not resolve to politics: {sorted(failures)}"
        )

    def test_registry_covers_all_politics_slugs(self):
        assert len(_REGISTRY) == len(POLITICS_CATEGORIES)

    def test_politics_profile_category_slugs_equals_whitelist(self):
        assert _POLITICS_PROFILE.category_slugs == POLITICS_CATEGORIES

    def test_default_profile_has_empty_category_slugs(self):
        assert _DEFAULT_PROFILE.category_slugs == frozenset()

    def test_default_profile_base_rate_adjustment_zero(self):
        assert _DEFAULT_PROFILE.base_rate_adjustment == 0.0

    def test_politics_profile_base_rate_adjustment_zero(self):
        # Phase 23 may change this; for now placeholder must be 0.0
        assert _POLITICS_PROFILE.base_rate_adjustment == 0.0


class TestPoliticsProfileContent:
    """SPEC-01 and SPEC-02: Politics profile has concrete domain guidance content."""

    def test_context_focus_areas_has_polls_guidance(self):
        fa_combined = " ".join(_POLITICS_PROFILE.context_focus_areas).lower()
        assert "poll" in fa_combined

    def test_context_focus_areas_has_fundraising_guidance(self):
        fa_combined = " ".join(_POLITICS_PROFILE.context_focus_areas).lower()
        assert "fundrais" in fa_combined

    def test_context_focus_areas_has_procedural_stage_guidance(self):
        fa_combined = " ".join(_POLITICS_PROFILE.context_focus_areas).lower()
        assert "procedur" in fa_combined or "stage" in fa_combined

    def test_context_focus_areas_has_institutional_factors(self):
        fa_combined = " ".join(_POLITICS_PROFILE.context_focus_areas).lower()
        assert (
            "institutional" in fa_combined
            or "committee" in fa_combined
            or "leadership" in fa_combined
        )

    def test_context_focus_areas_has_comparable_elections(self):
        fa_combined = " ".join(_POLITICS_PROFILE.context_focus_areas).lower()
        assert (
            "comparable" in fa_combined
            or "historical" in fa_combined
            or "analogue" in fa_combined
        )

    def test_context_focus_areas_minimum_count(self):
        assert len(_POLITICS_PROFILE.context_focus_areas) >= 5

    def test_bear_guidance_covers_procedural_friction(self):
        guidance = _POLITICS_PROFILE.bear_domain_guidance.lower()
        assert (
            "filibuster" in guidance
            or "committee" in guidance
            or "kill" in guidance
            or "veto" in guidance
            or "friction" in guidance
            or "procedural" in guidance
        )

    def test_bear_guidance_covers_opposition_signals(self):
        guidance = _POLITICS_PROFILE.bear_domain_guidance.lower()
        assert (
            "opposition" in guidance
            or "defect" in guidance
            or "discipline" in guidance
        )

    def test_bear_guidance_covers_timeline_risks(self):
        guidance = _POLITICS_PROFILE.bear_domain_guidance.lower()
        assert (
            "timeline" in guidance
            or "delay" in guidance
            or "lame duck" in guidance
            or "calendar" in guidance
            or "deadline" in guidance
        )

    def test_bull_guidance_covers_coalition_strength(self):
        guidance = _POLITICS_PROFILE.bull_domain_guidance.lower()
        assert (
            "coalition" in guidance
            or "whip" in guidance
            or "co-sponsor" in guidance
            or "endorsement" in guidance
        )

    def test_bull_guidance_covers_procedural_momentum(self):
        guidance = _POLITICS_PROFILE.bull_domain_guidance.lower()
        assert (
            "momentum" in guidance
            or "cloture" in guidance
            or "committee" in guidance
            or "schedule" in guidance
            or "floor" in guidance
        )

    def test_calibrator_guidance_covers_procedural_weighting(self):
        guidance = _POLITICS_PROFILE.calibrator_domain_guidance.lower()
        assert "procedural" in guidance or "stage" in guidance

    def test_calibrator_guidance_covers_election_vs_legislation(self):
        guidance = _POLITICS_PROFILE.calibrator_domain_guidance.lower()
        assert "election" in guidance and (
            "legislat" in guidance or "bill" in guidance
        )

    def test_no_placeholder_strings_remain(self):
        assert "[placeholder" not in _POLITICS_PROFILE.context_system_prompt
        assert "[placeholder" not in _POLITICS_PROFILE.bear_domain_guidance
        assert "[placeholder" not in _POLITICS_PROFILE.bull_domain_guidance
        assert "[placeholder" not in _POLITICS_PROFILE.calibrator_domain_guidance


class TestDefaultProfileNeutral:
    """SPEC-03: Default profile fields are all empty — no behavioral change."""

    def test_default_context_system_prompt_is_empty_string(self):
        assert _DEFAULT_PROFILE.context_system_prompt == ""

    def test_default_context_focus_areas_is_empty_list(self):
        assert _DEFAULT_PROFILE.context_focus_areas == []

    def test_default_bear_guidance_is_empty_string(self):
        assert _DEFAULT_PROFILE.bear_domain_guidance == ""

    def test_default_bull_guidance_is_empty_string(self):
        assert _DEFAULT_PROFILE.bull_domain_guidance == ""

    def test_default_calibrator_guidance_is_empty_string(self):
        assert _DEFAULT_PROFILE.calibrator_domain_guidance == ""

    def test_unknown_category_guidance_all_empty(self):
        profile = get_domain_profile("unknown-xyz")
        assert all(
            g == ""
            for g in [
                profile.context_system_prompt,
                profile.bear_domain_guidance,
                profile.bull_domain_guidance,
                profile.calibrator_domain_guidance,
            ]
        )

    def test_unknown_category_focus_areas_empty(self):
        profile = get_domain_profile("unknown-xyz")
        assert profile.context_focus_areas == []
