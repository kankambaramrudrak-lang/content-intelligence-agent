from __future__ import annotations

import json
from dataclasses import replace
from datetime import date

import pytest

from cia.agent.strategist import (
    Strategist,
    StrategistInputError,
    StrategistResponseError,
)
from cia.data.schema import PostRecord
from cia.memory.store import MemoryItem, MemoryUnavailable


AREAS = ("topic", "format", "voice", "gap")


def sample_posts(brand_id="growthcraft-saas", *, count=5, known_metrics=True):
    return [
        PostRecord(
            post_id=f"p-{index}",
            platform="linkedin",
            published_date=date(2026, 1, index),
            caption="A synthetic case study.",
            content_format="customer-story-carousel",
            topic="customer-stories",
            impressions=1_000 if known_metrics else None,
            likes=40 if known_metrics else None,
            comments=10 if known_metrics else None,
            shares=5 if known_metrics else None,
            saves=None,
            clicks=None,
            engagement_rate=None,
            brand_id=brand_id,
        )
        for index in range(1, count + 1)
    ]


def recommendation_json(evidence_ids=None, *, suggestion="Test a short customer story.", assumptions=None):
    evidence_ids = list(evidence_ids or [])
    assumptions = assumptions or ["The audience may respond to this; test it before treating it as a fact."]
    return json.dumps({
        "recommendations": [
            {
                "area": area,
                "suggestion": suggestion,
                "evidence_ids": evidence_ids,
                "assumptions": assumptions,
            }
            for area in AREAS
        ]
    })


class FakeLLM:
    def __init__(self, response_factory=None):
        self.calls = []
        self.response_factory = response_factory

    def generate_json(self, system_prompt, user_prompt):
        self.calls.append((system_prompt, user_prompt))
        if self.response_factory:
            return self.response_factory(system_prompt, user_prompt)
        payload = json.loads(user_prompt)
        ids = [item["id"] for item in payload["evidence_catalog"]]
        return recommendation_json(ids[:1])


class FakeMemory:
    def __init__(self, items=None, *, fail=False):
        self.items = items or []
        self.fail = fail
        self.calls = []

    def recall(self, ctx, query, *, max_items, budget):
        self.calls.append((ctx, query, max_items, budget))
        if self.fail:
            raise MemoryUnavailable()
        return self.items


def test_recommendations_separate_canonical_evidence_from_assumptions(brand):
    memory_item = MemoryItem(
        id="hindsight-memory-1",
        text="The SaaS brand uses a plain, practical voice.",
        type="world",
        tags=[f"brand:{brand.brand_id}", "kind:profile"],
        document_id=None,
        score=0.9,
    )
    memory = FakeMemory([memory_item])
    llm = FakeLLM(lambda *_: recommendation_json(["D03", "H01"]))

    result = Strategist(memory, llm).recommend(brand, sample_posts(), "Suggest next week's content.")

    assert len(result.recommendations) == 4
    assert {item.area for item in result.recommendations} == set(AREAS)
    assert all(item.assumptions for item in result.recommendations)
    assert all(item.evidence for item in result.recommendations)
    assert result.memory_status == "available"
    assert any(fact.source_id == "hindsight-memory-1" for fact in result.evidence)
    assert "calculated median engagement rate" in " ".join(
        fact.statement for item in result.recommendations for fact in item.evidence
    )
    assert "A synthetic case study." not in llm.calls[0][1]


def test_every_recall_uses_same_server_context_and_foreign_memory_is_dropped(brand):
    foreign = MemoryItem(
        id="foreign-memory",
        text="Other brand's secret launch plan.",
        type="world",
        tags=["brand:otheragency-retail", "kind:profile"],
        document_id=None,
        score=1.0,
    )
    memory = FakeMemory([foreign])
    llm = FakeLLM()

    result = Strategist(memory, llm).recommend(brand, [], "Suggest content.")

    assert len(memory.calls) == 3
    assert all(call[0] is brand for call in memory.calls)
    assert all(call[2:] == (8, "low") for call in memory.calls)
    prompt = llm.calls[0][1]
    assert "Other brand's secret launch plan" not in prompt
    assert all(fact.source_id != "foreign-memory" for fact in result.evidence)
    assert result.memory_status == "empty"


def test_unscoped_or_foreign_posts_fail_before_memory_or_groq(brand):
    memory = FakeMemory()
    llm = FakeLLM()
    foreign_post = replace(sample_posts(count=1)[0], brand_id="growthcraft-fitness")

    with pytest.raises(StrategistInputError, match="selected brand"):
        Strategist(memory, llm).recommend(brand, [foreign_post], "Give an idea.")
    assert memory.calls == []
    assert llm.calls == []


def test_empty_history_and_insufficient_metrics_are_explicit(brand):
    llm = FakeLLM()
    empty = Strategist(FakeMemory(), llm).recommend(brand, [], "Give a first-post idea.")
    assert empty.history_status == "empty"
    assert any("No validated historical posts" in fact.statement for fact in empty.evidence)
    assert any("No validated post history" in item for item in empty.limitations)

    llm = FakeLLM()
    partial = Strategist(FakeMemory(), llm).recommend(
        brand,
        sample_posts(count=4, known_metrics=False),
        "Suggest content without guessing metrics.",
    )
    catalog = json.loads(llm.calls[0][1])["evidence_catalog"]
    assert any("other 4 rates remain unknown" in item["fact"] for item in catalog)
    assert any("at least five known rates" in item["fact"] for item in catalog)
    assert all("median engagement rate was" not in item["fact"] for item in catalog)
    assert any("unknown for 4 of 4" in item for item in partial.limitations)


def test_memory_failure_degrades_with_an_explicit_limitation(brand):
    llm = FakeLLM()
    result = Strategist(FakeMemory(fail=True), llm).recommend(brand, sample_posts(count=1), "Suggest content.")
    assert result.memory_status == "unavailable"
    assert any("Hindsight memories were unavailable" in item for item in result.limitations)
    assert len(result.recommendations) == 4


@pytest.mark.parametrize("response", ["not json", '{"wrong":[]}'])
def test_malformed_groq_response_is_rejected(brand, response):
    llm = FakeLLM(lambda *_: response)
    with pytest.raises(StrategistResponseError):
        Strategist(FakeMemory(), llm).recommend(brand, [], "Give an idea.")


def test_fabricated_evidence_ids_are_rejected(brand):
    llm = FakeLLM(lambda *_: recommendation_json(["made-up-id"]))
    with pytest.raises(StrategistResponseError, match="not supplied"):
        Strategist(FakeMemory(), llm).recommend(brand, [], "Give an idea.")


def test_malformed_non_string_recommendation_area_is_rejected(brand):
    payload = json.loads(recommendation_json())
    payload["recommendations"][0]["area"] = []
    llm = FakeLLM(lambda *_: json.dumps(payload))

    with pytest.raises(StrategistResponseError, match="duplicate or unknown"):
        Strategist(FakeMemory(), llm).recommend(brand, [], "Give an idea.")


def test_generated_performance_metrics_are_rejected(brand):
    llm = FakeLLM(lambda *_: recommendation_json(suggestion="Try a format that gets 30% more engagement."))
    with pytest.raises(StrategistResponseError, match="unsupported performance metric"):
        Strategist(FakeMemory(), llm).recommend(brand, sample_posts(), "Suggest content.")


def test_unscoped_post_input_is_rejected(brand):
    llm = FakeLLM()
    with pytest.raises(StrategistInputError, match="validated post records"):
        Strategist(FakeMemory(), llm).recommend(brand, ["raw CSV row"], "Give an idea.")
