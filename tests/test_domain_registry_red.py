"""Minimal failing test to drive TDD RED phase for domain_registry."""
import pytest


def test_domain_registry_module_exists():
    from scout.domain_registry import DomainProfile, get_domain_profile  # noqa: F401
