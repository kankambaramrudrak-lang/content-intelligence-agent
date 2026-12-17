from __future__ import annotations

import json

import pytest

from cia.brands import AuthError, BrandAccessError, BrandContext, Registry


def test_login_success_returns_agency_name(registry):
    assert registry.login("growthcraft", "growth-test-password") == "GrowthCraft Media"


@pytest.mark.parametrize(("agency", "password"), [
    ("growthcraft", "wrong"),
    ("unknown", "wrong"),
])
def test_wrong_password_or_agency_has_generic_error(registry, agency, password):
    with pytest.raises(AuthError, match="Agency or password is incorrect"):
        registry.login(agency, password)


@pytest.mark.parametrize(("agency", "slug"), [
    ("growthcraft", "retail"),
    ("otheragency", "saas"),
    ("growthcraft", "unknown"),
])
def test_registry_rejects_unowned_or_unknown_brands(registry, agency, slug):
    with pytest.raises(BrandAccessError):
        registry.resolve(agency, slug)


def test_bank_ids_are_distinct_and_stable_after_reload(tmp_path, settings):
    path = tmp_path / "registry.json"
    first = Registry(path, settings)
    saas = first.resolve("growthcraft", "saas")
    fitness = first.resolve("growthcraft", "fitness")
    assert saas.bank_id != fitness.bank_id
    assert saas.bank_id.startswith("cia-growthcraft-saas-")

    reloaded = Registry(path, settings)
    assert reloaded.resolve("growthcraft", "saas").bank_id == saas.bank_id
    assert json.loads(path.read_text(encoding="utf-8"))["growthcraft"]["saas"]["bank_id"] == saas.bank_id


def test_list_brands_only_returns_agency_owned_slugs(registry):
    assert registry.list_brands("growthcraft") == ["saas", "fitness", "fashion"]
    assert registry.list_brands("otheragency") == ["retail"]
    assert registry.list_brands("unknown") == []


def test_brand_context_requires_registry_sentinel():
    with pytest.raises(BrandAccessError):
        BrandContext("growthcraft", "saas", "growthcraft-saas", "cia-growthcraft-saas-1234abcd", object())
