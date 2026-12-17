from __future__ import annotations

from types import MappingProxyType

import pytest

from cia.brands import Registry
from cia.config import Settings


@pytest.fixture
def settings(tmp_path):
    return Settings(
        hindsight_base_url="https://example.invalid",
        hindsight_api_key="test-hindsight-key-value",
        groq_api_key="test-groq-key-value",
        registry_path=tmp_path / "registry.json",
        demo_agencies=MappingProxyType({
            "growthcraft": "growth-test-password",
            "otheragency": "other-test-password",
        }),
    )


@pytest.fixture
def registry(tmp_path, settings):
    return Registry(tmp_path / "registry.json", settings)


@pytest.fixture
def brand(registry):
    return registry.resolve("growthcraft", "saas")
