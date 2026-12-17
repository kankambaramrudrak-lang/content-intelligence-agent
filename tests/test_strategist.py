from __future__ import annotations

import json
from dataclasses import replace
from datetime import date

import pytest

from cia.agent.strategist import (
    Strategist,
    StrategistInputError,
    StrategistResponseError,
    _MAX_CONTEXT_RECALL_QUERY_CHARS,
    _MAX_RECALL_QUESTION_CHARS,
    _MAX_RECALL_TOPIC_CHARS,
    _MAX_RECALL_TOPICS,
    _RECALL_QUERIES,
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

    assert len(memory.calls) == 4
    assert all(call[0] is brand for call in memory.calls)
    assert all(call[2:] == (8, "low") for call in memory.calls)
    assert tuple(call[1] for call in memory.calls[:3]) == _RECALL_QUERIES
    assert "Suggest content." in memory.calls[3][1]
    assert "(none supplied)" in memory.calls[3][1]
    prompt = llm.calls[0][1]
    assert "Other brand's secret launch plan" not in prompt
    assert all(fact.source_id != "foreign-memory" for fact in result.evidence)
    assert result.memory_status == "empty"


def test_question_specific_recall_adds_matching_memory_to_groq_prompt(brand):
    active_memory = MemoryItem(
        id="zebra-challenge-memory",
        text="The brand ran a Zebra Mobility Challenge series.",
        type="world",
        tags=[f"brand:{brand.brand_id}", "kind:post"],
        document_id=None,
        score=0.9,
    )

    class QuestionMemory(FakeMemory):
        def recall(self, ctx, query, *, max_items, budget):
            self.calls.append((ctx, query, max_items, budget))
            return [active_memory] if "Zebra Mobility Challenge" in query else []

    memory = QuestionMemory()
    llm = FakeLLM()
    result = Strategist(memory, llm).recommend(
        brand,
        sample_posts(count=2),
        "What did we learn from the Zebra Mobility Challenge?",
    )

    assert len(memory.calls) == 4
    assert memory.calls[0][1:2] == (_RECALL_QUERIES[0],)
    assert "Zebra Mobility Challenge" in memory.calls[3][1]
    assert any(fact.source_id == "zebra-challenge-memory" for fact in result.evidence)
    prompt = json.loads(llm.calls[0][1])
    assert any(item["id"] == "H01" and "Zebra Mobility Challenge" in item["fact"] for item in prompt["evidence_catalog"])


def test_context_recall_is_still_issued_when_generic_queries_fill_memory_limit(brand):
    generic_items = [
        MemoryItem(
            id=f"generic-{index}",
            text=f"Validated brand memory {index}.",
            type="world",
            tags=[f"brand:{brand.brand_id}"],
            document_id=None,
            score=0.8,
        )
        for index in range(6)
    ]
    context_item = MemoryItem(
        id="question-specific",
        text="A relevant memory for the specific campaign question.",
        type="world",
        tags=[f"brand:{brand.brand_id}"],
        document_id=None,
        score=0.9,
    )

    class FullGenericMemory(FakeMemory):
        def recall(self, ctx, query, *, max_items, budget):
            self.calls.append((ctx, query, max_items, budget))
            if query == _RECALL_QUERIES[0]:
                return generic_items
            if query not in _RECALL_QUERIES and "Current strategy question:" in query:
                return [context_item]
            return []

    memory = FullGenericMemory()
    result = Strategist(memory, FakeLLM()).recommend(brand, [], "Investigate a specific campaign.")

    assert len(memory.calls) == 4
    assert "Investigate a specific campaign." in memory.calls[3][1]
    memory_facts = [fact for fact in result.evidence if fact.source == "hindsight memory"]
    assert len(memory_facts) == 6
    assert any(fact.source_id == "question-specific" for fact in memory_facts)
    assert [fact.id for fact in memory_facts] == [f"H{index:02d}" for index in range(1, 7)]


def test_overlapping_context_memory_keeps_priority_past_generic_cutoff(brand):
    generic_items = [
        MemoryItem(
            id=f"g{index}",
            text=f"Generic result {index}.",
            type="world",
            tags=[f"brand:{brand.brand_id}"],
            document_id=None,
            score=0.8,
        )
        for index in range(1, 9)
    ]

    class OverlappingMemory(FakeMemory):
        def recall(self, ctx, query, *, max_items, budget):
            self.calls.append((ctx, query, max_items, budget))
            if query == _RECALL_QUERIES[0]:
                return generic_items
            if "Current strategy question:" in query:
                return [generic_items[-1]]
            return []

    memory = OverlappingMemory()
    result = Strategist(memory, FakeLLM()).recommend(brand, [], "Ask about g8.")
    facts = [fact for fact in result.evidence if fact.source == "hindsight memory"]

    assert len(memory.calls) == 4
    assert len(facts) == 6
    assert facts[0].source_id == "g8"
    assert len({fact.source_id for fact in facts}) == 6
    assert [fact.id for fact in facts] == [f"H{index:02d}" for index in range(1, 7)]


def test_selection_reserves_three_context_and_three_generic_memories(brand):
    context_items = [
        MemoryItem(
            id=f"context-{index}",
            text=f"Question-matched result {index}.",
            type="world",
            tags=[f"brand:{brand.brand_id}"],
            document_id=None,
            score=0.9,
        )
        for index in range(1, 5)
    ]
    generic_items = [
        MemoryItem(
            id=f"generic-{index}",
            text=f"General result {index}.",
            type="world",
            tags=[f"brand:{brand.brand_id}"],
            document_id=None,
            score=0.8,
        )
        for index in range(1, 5)
    ]

    class SplitMemory(FakeMemory):
        def recall(self, ctx, query, *, max_items, budget):
            self.calls.append((ctx, query, max_items, budget))
            if query == _RECALL_QUERIES[0]:
                return generic_items
            if "Current strategy question:" in query:
                return context_items
            return []

    result = Strategist(SplitMemory(), FakeLLM()).recommend(brand, [], "Find a matching idea.")
    facts = [fact for fact in result.evidence if fact.source == "hindsight memory"]

    assert len([fact for fact in facts if fact.source_id.startswith("context-")]) == 3
    assert len([fact for fact in facts if fact.source_id.startswith("generic-")]) == 3
    assert len(facts) == 6


def test_context_results_backfill_when_generic_results_are_sparse(brand):
    generic_item = MemoryItem(
        id="generic-only",
        text="A general brand memory.",
        type="world",
        tags=[f"brand:{brand.brand_id}"],
        document_id=None,
        score=0.8,
    )
    context_items = [
        MemoryItem(
            id=f"context-{index}",
            text=f"A question-matched memory {index}.",
            type="world",
            tags=[f"brand:{brand.brand_id}"],
            document_id=None,
            score=0.9,
        )
        for index in range(1, 7)
    ]

    class SparseGenericMemory(FakeMemory):
        def recall(self, ctx, query, *, max_items, budget):
            self.calls.append((ctx, query, max_items, budget))
            if query == _RECALL_QUERIES[0]:
                return [generic_item]
            if "Current strategy question:" in query:
                return context_items
            return []

    result = Strategist(SparseGenericMemory(), FakeLLM()).recommend(brand, [], "Find a specific match.")
    facts = [fact for fact in result.evidence if fact.source == "hindsight memory"]

    assert len(facts) == 6
    assert facts[0].source_id == "context-1"
    assert {fact.source_id for fact in facts} == {"generic-only", *(f"context-{i}" for i in range(1, 6))}


def test_fewer_than_three_context_results_leave_slots_for_generic_results(brand):
    context_items = [
        MemoryItem(
            id=f"context-{index}",
            text=f"Question-matched result {index}.",
            type="world",
            tags=[f"brand:{brand.brand_id}"],
            document_id=None,
            score=0.9,
        )
        for index in range(1, 3)
    ]
    generic_items = [
        MemoryItem(
            id=f"generic-{index}",
            text=f"General result {index}.",
            type="world",
            tags=[f"brand:{brand.brand_id}"],
            document_id=None,
            score=0.8,
        )
        for index in range(1, 7)
    ]

    class FewContextMemory(FakeMemory):
        def recall(self, ctx, query, *, max_items, budget):
            self.calls.append((ctx, query, max_items, budget))
            if query == _RECALL_QUERIES[0]:
                return generic_items
            if "Current strategy question:" in query:
                return context_items
            return []

    result = Strategist(FewContextMemory(), FakeLLM()).recommend(brand, [], "Find a related idea.")
    facts = [fact for fact in result.evidence if fact.source == "hindsight memory"]

    assert len(facts) == 6
    assert len([fact for fact in facts if fact.source_id.startswith("context-")]) == 2
    assert len([fact for fact in facts if fact.source_id.startswith("generic-")]) == 4


def test_foreign_brand_context_result_is_rejected(brand):
    foreign = MemoryItem(
        id="foreign-context-memory",
        text="A different brand's private campaign details.",
        type="world",
        tags=["brand:other-brand"],
        document_id=None,
        score=1.0,
    )

    class ForeignContextMemory(FakeMemory):
        def recall(self, ctx, query, *, max_items, budget):
            self.calls.append((ctx, query, max_items, budget))
            return [foreign] if "Current strategy question:" in query else []

    memory = ForeignContextMemory()
    result = Strategist(memory, FakeLLM()).recommend(brand, [], "Find a campaign example.")

    assert len(memory.calls) == 4
    assert result.memory_status == "empty"
    assert all(fact.source_id != "foreign-context-memory" for fact in result.evidence)


def test_question_secret_near_start_is_redacted_with_clean_topic(brand):
    posts = [replace(sample_posts(count=1)[0], topic="customer stories")]
    request = "API_KEY=not-a-real-secret What worked in past customer stories?"
    memory = FakeMemory()

    Strategist(memory, FakeLLM()).recommend(brand, posts, request)

    context_query = memory.calls[3][1]
    assert "not-a-real-secret" not in context_query
    assert "[redacted credential]" in context_query
    assert "customer stories" in context_query


def test_context_query_failure_keeps_generic_results_and_marks_partial(brand):
    generic_item = MemoryItem(
        id="generic-success",
        text="A general brand memory.",
        type="world",
        tags=[f"brand:{brand.brand_id}"],
        document_id=None,
        score=0.8,
    )

    class ContextFailureMemory(FakeMemory):
        def recall(self, ctx, query, *, max_items, budget):
            self.calls.append((ctx, query, max_items, budget))
            if "Current strategy question:" in query:
                raise MemoryUnavailable()
            return [generic_item]

    memory = ContextFailureMemory()
    result = Strategist(memory, FakeLLM()).recommend(brand, [], "Find a related example.")

    assert len(memory.calls) == 4
    assert result.memory_status == "partial"
    assert any(fact.source_id == "generic-success" for fact in result.evidence)


def test_only_context_query_success_returns_its_memory(brand):
    context_item = MemoryItem(
        id="context-only-success",
        text="A question-specific brand memory.",
        type="world",
        tags=[f"brand:{brand.brand_id}"],
        document_id=None,
        score=0.9,
    )

    class ContextOnlyMemory(FakeMemory):
        def recall(self, ctx, query, *, max_items, budget):
            self.calls.append((ctx, query, max_items, budget))
            return [context_item] if "Current strategy question:" in query else []

    memory = ContextOnlyMemory()
    result = Strategist(memory, FakeLLM()).recommend(brand, [], "Find this specific memory.")

    assert len(memory.calls) == 4
    assert result.memory_status == "available"
    assert [fact.source_id for fact in result.evidence if fact.source == "hindsight memory"] == [
        "context-only-success"
    ]


def test_memory_facts_are_deduplicated_across_all_queries_and_capped_at_six(brand):
    shared = MemoryItem(
        id="shared-memory",
        text="A repeated memory returned by multiple searches.",
        type="world",
        tags=[f"brand:{brand.brand_id}"],
        document_id=None,
        score=0.9,
    )
    items_by_query = {
        _RECALL_QUERIES[0]: [shared] + [
            MemoryItem(
                id=f"generic-{index}",
                text=f"Generic memory {index}.",
                type="world",
                tags=[f"brand:{brand.brand_id}"],
                document_id=None,
                score=0.8,
            )
            for index in range(1, 5)
        ],
        _RECALL_QUERIES[1]: [shared, MemoryItem(
            id="second-query-memory",
            text="A unique memory from the second search.",
            type="world",
            tags=[f"brand:{brand.brand_id}"],
            document_id=None,
            score=0.8,
        )],
        _RECALL_QUERIES[2]: [shared],
    }

    class MultipleQueryMemory(FakeMemory):
        def recall(self, ctx, query, *, max_items, budget):
            self.calls.append((ctx, query, max_items, budget))
            return items_by_query.get(query, [shared])

    memory = MultipleQueryMemory()
    result = Strategist(memory, FakeLLM()).recommend(brand, [], "Find prior examples.")
    facts = [fact for fact in result.evidence if fact.source == "hindsight memory"]

    assert len(memory.calls) == 4
    assert len(facts) == 6
    assert len({fact.source_id for fact in facts}) == len(facts)
    assert [fact.id for fact in facts] == [f"H{index:02d}" for index in range(1, 7)]


@pytest.mark.parametrize("candidate_count, expected_count", [(0, 0), (4, 4), (6, 6), (12, 6)])
def test_hindsight_evidence_count_never_exceeds_six(brand, candidate_count, expected_count):
    items = [
        MemoryItem(
            id=f"memory-{index}",
            text=f"Memory fact {index}.",
            type="world",
            tags=[f"brand:{brand.brand_id}"],
            document_id=None,
            score=0.8,
        )
        for index in range(candidate_count)
    ]

    class RepeatedCandidatesMemory(FakeMemory):
        def recall(self, ctx, query, *, max_items, budget):
            self.calls.append((ctx, query, max_items, budget))
            return items

    memory = RepeatedCandidatesMemory()
    result = Strategist(memory, FakeLLM()).recommend(brand, [], "Suggest an idea.")
    facts = [fact for fact in result.evidence if fact.source == "hindsight memory"]

    assert len(memory.calls) == 4
    assert len(facts) == expected_count
    assert len(facts) <= 6
    assert [fact.id for fact in facts] == [f"H{index:02d}" for index in range(1, expected_count + 1)]


def test_context_recall_includes_limited_validated_topics_and_question(brand):
    posts = [
        replace(post, topic=f"fitness-topic-{index}-" + "x" * 100)
        for index, post in enumerate(sample_posts(count=6), start=1)
    ]
    memory = FakeMemory()
    result = Strategist(memory, FakeLLM()).recommend(
        brand,
        posts,
        "Compare these topics for next month.",
    )
    query = memory.calls[3][1]
    labels = query.partition("Validated dataset topics: ")[2].split(", ")

    assert "Compare these topics for next month." in query
    assert len(labels) == _MAX_RECALL_TOPICS
    assert all(len(label) <= _MAX_RECALL_TOPIC_CHARS for label in labels)
    assert len(query) <= _MAX_CONTEXT_RECALL_QUERY_CHARS
    assert result.memory_status == "empty"


def test_empty_dataset_context_query_keeps_question_without_inventing_topics(brand):
    memory = FakeMemory()
    Strategist(memory, FakeLLM()).recommend(brand, [], "What should we test first?")

    query = memory.calls[3][1]
    assert "What should we test first?" in query
    assert "Validated dataset topics: (none supplied)" in query
    assert len(query) <= _MAX_CONTEXT_RECALL_QUERY_CHARS


def test_context_recall_sanitizes_and_bounds_untrusted_question_and_topics(brand):
    posts = [replace(sample_posts(count=1)[0], topic="Launch API_KEY=not-a-real-secret " + "z" * 100)]
    request = "Zebra Mobility Challenge " + "question " * 200 + " API_KEY=not-a-real-secret"
    memory = FakeMemory()
    Strategist(memory, FakeLLM()).recommend(brand, posts, request)

    query = memory.calls[3][1]
    question = query.partition("Validated dataset topics:")[0]
    topics = query.partition("Validated dataset topics:")[2]
    assert len(question.partition("Current strategy question: ")[2].strip()) <= _MAX_RECALL_QUESTION_CHARS
    assert "not-a-real-secret" not in query
    assert "[redacted credential]" in query
    assert len(topics.strip()) <= _MAX_RECALL_TOPIC_CHARS
    assert len(query) <= _MAX_CONTEXT_RECALL_QUERY_CHARS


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
