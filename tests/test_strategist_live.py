from __future__ import annotations

import os
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from dotenv import load_dotenv

from cia.agent.llm import GroqChat
from cia.agent.strategist import Strategist
from cia.brands import Registry
from cia.config import get_settings
from cia.memory.store import MemoryStore


pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(os.environ.get("RUN_LIVE") != "1", reason="set RUN_LIVE=1 for live Groq and Hindsight calls"),
]


def test_live_strategist_uses_brand_memory_and_returns_separated_recommendations(tmp_path):
    root = Path(__file__).resolve().parents[1]
    load_dotenv(root / ".env")
    settings = replace(get_settings(), registry_path=tmp_path / "registry.json")
    registry = Registry(settings=settings)
    brand = registry.resolve("growthcraft", "saas")
    store = MemoryStore(settings=settings)
    try:
        store.ensure_bank(brand)
        store.retain(
            brand,
            "Synthetic SaaS brand voice is clear, practical, and focused on customer implementation stories.",
            kind="profile",
            extra_tags=["source:synthetic"],
        )
        with GroqChat(settings) as llm:
            result = Strategist(store, llm).recommend(
                brand,
                [],
                "Suggest a small set of useful content experiments for next week.",
            )
        assert {item.area for item in result.recommendations} == {"topic", "format", "voice", "gap"}
        assert all(item.assumptions for item in result.recommendations)
        assert result.memory_status == "available"
        assert any(item.source == "hindsight memory" for item in result.evidence)
        voice = next(item for item in result.recommendations if item.area == "voice")
        assert any(fact.source == "hindsight memory" for fact in voice.evidence)
        print("live strategist returned four separated recommendations using isolated synthetic brand memory")
    finally:
        cleanup_failed = False
        try:
            store.delete_bank(brand)
        except Exception:
            cleanup_failed = True
        store.close()
        if cleanup_failed and sys.exc_info()[0] is None:
            pytest.fail("The temporary strategist bank could not be deleted.")
