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
