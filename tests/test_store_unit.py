from __future__ import annotations

import json
import time

import pytest

from cia.brands import BrandContext
from cia.memory.activity import ActivityEvent, ActivityLog, new_event
from cia.memory.store import MemoryItem, MemoryStore, MemoryUnavailable
from tests.fakes import FakeHindsight, result


def make_store(tmp_path, brand, fake=None):
    activity = ActivityLog(tmp_path / "activity.jsonl")
    fake = fake or FakeHindsight()
    return MemoryStore(client=fake, activity=activity), fake, activity


def test_retain_always_adds_active_brand_and_kind_tags(tmp_path, brand):
    store, fake, _ = make_store(tmp_path, brand)
    store.retain(brand, "short content", kind="post", extra_tags=["topic:launch", "brand:other-scope"])
    call = fake.calls["retain"][0]
    assert call["tags"] == [f"brand:{brand.brand_id}", "kind:post", "topic:launch"]
    assert fake.calls["retain"][0]["bank_id"] == brand.bank_id


def test_retain_batch_adds_scope_tags_per_item(tmp_path, brand):
    store, fake, _ = make_store(tmp_path, brand)
    assert store.retain_batch(brand, [{"content": "one", "tags": ["topic:one"]}], kind="post") == 1
    assert fake.calls["retain_batch"][0]["items"][0]["tags"] == [
        f"brand:{brand.brand_id}", "kind:post", "topic:one"
    ]


def test_recall_and_reflect_use_strict_active_brand_filter(tmp_path, brand):
    store, fake, _ = make_store(tmp_path, brand)
    fake.recall_results = [result(tags=[f"brand:{brand.brand_id}"])]
    store.recall(brand, "query")
    reflected = store.reflect(brand, "patterns")
    assert reflected.based_on_count == 2
    assert fake.calls["recall"][0]["tags"] == [f"brand:{brand.brand_id}"]
    assert fake.calls["recall"][0]["tags_match"] == "all_strict"
    assert fake.calls["reflect"][0]["tags"] == [f"brand:{brand.brand_id}"]
    assert fake.calls["reflect"][0]["tags_match"] == "all_strict"
    assert fake.calls["reflect"][0]["include_facts"] is True
    assert "topic frequency" in fake.calls["reflect"][0]["query"]
    assert "at least five supporting posts" in fake.calls["reflect"][0]["query"]


def test_reflect_counts_only_active_brand_memory_facts_and_warns_on_foreign(tmp_path, brand, caplog):
    store, fake, activity = make_store(tmp_path, brand)
    active_tag = f"brand:{brand.brand_id}"
    fake.reflect_response = type("Response", (), {
        "text": "A reflection.",
        "based_on": type("BasedOn", (), {
            "memories": [
                result("active-1", tags=[active_tag]),
                result("active-2", tags=[active_tag]),
                result("foreign-secret-id", "Private foreign memory.", tags=["brand:otheragency-retail"]),
            ],
            "mental_models": [object()],
            "directives": [object()],
        })(),
    })()

    with caplog.at_level("WARNING", logger="cia.memory.store"):
        reflected = store.reflect(brand, "patterns")

    assert reflected.based_on_count == 2
    assert "without the active brand tag" in caplog.text
    assert "foreign-secret-id" not in caplog.text
    assert "Private foreign memory" not in caplog.text
    security = [event for event in activity.for_brand(brand.brand_id) if event.op == "security"]
    assert len(security) == 1
    assert security[0].count == 1
    assert "foreign-secret-id" not in security[0].summary
    assert fake.calls["reflect"][0]["tags"] == [active_tag]
    assert fake.calls["reflect"][0]["tags_match"] == "all_strict"


def test_reflect_count_is_unavailable_when_based_on_is_missing(tmp_path, brand):
    store, fake, activity = make_store(tmp_path, brand)
    fake.reflect_response = type("Response", (), {"text": "A reflection.", "based_on": None})()

    reflected = store.reflect(brand, "patterns")

    assert reflected.based_on_count is None
    completed = [event for event in activity.for_brand(brand.brand_id) if event.op == "reflect"][-1]
    assert completed.count is None


def test_recall_drops_wrong_tagged_item_and_records_security_event(tmp_path, brand):
    store, fake, activity = make_store(tmp_path, brand)
    fake.recall_results = [
        result("good", tags=[f"brand:{brand.brand_id}"]),
        result("bad", tags=["brand:another-brand"]),
    ]
    memories = store.recall(brand, "query")
    assert [item.id for item in memories] == ["good"]
    events = activity.for_brand(brand.brand_id)
    assert [event.op for event in events].count("security") == 1
    assert "bad" not in events[-1].summary


def test_store_rejects_raw_bank_string(tmp_path):
    store, _, _ = make_store(tmp_path, None)
    with pytest.raises(TypeError):
        store.recall("cia-growthcraft-saas-1234abcd", "query")


def test_recall_retries_once_then_redacts_sdk_error(tmp_path, brand):
    fake = FakeHindsight()
    fake.failures["recall"] = 2
    store, _, activity = make_store(tmp_path, brand, fake)
    started = time.monotonic()
    with pytest.raises(MemoryUnavailable) as exc:
        store.recall(brand, "query")
    assert time.monotonic() - started >= 0.09
    assert len(fake.calls["recall"]) == 2
    assert str(exc.value) == "Memory service unavailable"
    assert "test-hindsight-key-value" not in str(exc.value)
    assert "example.invalid" not in str(exc.value)
    assert activity.for_brand(brand.brand_id)[-1].ok is False


def test_reflect_retries_once_and_write_is_not_retried(tmp_path, brand):
    fake = FakeHindsight()
    fake.failures["reflect"] = 2
    fake.failures["retain"] = 2
    store, _, _ = make_store(tmp_path, brand, fake)
    with pytest.raises(MemoryUnavailable):
        store.reflect(brand, "query")
    with pytest.raises(MemoryUnavailable):
        store.retain(brand, "text", kind="post")
    assert len(fake.calls["reflect"]) == 2
    assert len(fake.calls["retain"]) == 1


def test_activity_events_truncate_summary_and_exclude_memory_text(tmp_path, brand):
    log = ActivityLog(tmp_path / "activity.jsonl")
    event = new_event(
        brand.brand_id, "recall", "x" * 500, count=1,
        detail={"memory_text": "private full memory", "api_key": "hsk_secretvalue"},
    )
    log.add(event)
    assert len(event.summary) == 300
    stored = (tmp_path / "activity.jsonl").read_text(encoding="utf-8")
    assert "private full memory" not in stored
    assert "hsk_secretvalue" not in stored
    assert len(json.loads(stored)["summary"]) == 300


def test_recall_caps_result_count_and_text_length(tmp_path, brand):
    store, fake, _ = make_store(tmp_path, brand)
    fake.recall_results = [
        result(str(i), "z" * 1200, tags=[f"brand:{brand.brand_id}"]) for i in range(10)
    ]
    items = store.recall(brand, "query", max_items=20)
    assert len(items) == 8
    assert all(isinstance(item, MemoryItem) and len(item.text) == 1000 for item in items)


def test_client_is_lazy_single_and_closed(tmp_path, brand, settings, monkeypatch):
    fake = FakeHindsight()
    created = []

    def make_client(**kwargs):
        created.append(kwargs)
        return fake

    monkeypatch.setattr("cia.memory.store.Hindsight", make_client)
    store = MemoryStore(settings=settings, activity=ActivityLog(tmp_path / "activity.jsonl"))
    assert fake.calls == {}
    store.ensure_bank(brand)
    store.ensure_bank(brand)
    assert len(created) == 1
    assert len(fake.calls["create_bank"]) == 2
    store.close()
    assert fake.closed


def test_every_memory_operation_adds_a_safe_activity_event(tmp_path, brand):
    store, fake, activity = make_store(tmp_path, brand)
    fake.recall_results = [result(tags=[f"brand:{brand.brand_id}"])]
    store.ensure_bank(brand)
    store.retain(brand, "never log this body", kind="post")
    store.retain_batch(brand, [{"content": "never log this batch"}], kind="post")
    store.recall(brand, "query")
    store.reflect(brand, "patterns")
    store.delete_bank(brand)
    events = activity.for_brand(brand.brand_id)
    assert [event.op for event in events] == ["bank", "retain", "retain", "recall", "reflect", "bank"]
    stored = (tmp_path / "activity.jsonl").read_text(encoding="utf-8")
    assert "never log this body" not in stored
    assert "never log this batch" not in stored


def test_wait_until_recallable_returns_true_then_false(tmp_path, brand, monkeypatch):
    store, fake, _ = make_store(tmp_path, brand)
    monkeypatch.setattr("cia.memory.store.time.sleep", lambda _seconds: None)
    monkeypatch.setattr("cia.memory.store.time.monotonic", iter([0, 0, 0, 1]).__next__)
    fake.recall_results = [result(tags=[f"brand:{brand.brand_id}"])]
    assert store.wait_until_recallable(brand, "query", timeout_s=1)


def test_wait_until_recallable_returns_false_on_timeout(tmp_path, brand, monkeypatch):
    store, _, _ = make_store(tmp_path, brand)
    ticks = iter([0, 1])
    monkeypatch.setattr("cia.memory.store.time.sleep", lambda _seconds: None)
    monkeypatch.setattr("cia.memory.store.time.monotonic", lambda: next(ticks))
    assert store.wait_until_recallable(brand, "query", timeout_s=1) is False


def test_activity_is_bounded_and_filtered_per_brand(tmp_path, brand, registry):
    other = registry.resolve("otheragency", "retail")
    log = ActivityLog(tmp_path / "activity.jsonl", capacity=2)
    for i in range(3):
        log.add(new_event(brand.brand_id, "retain", f"event {i}"))
    log.add(new_event(other.brand_id, "recall", "other"))
    assert [e.summary for e in log.for_brand(brand.brand_id)] == ["event 2"]
    assert log.for_brand(other.brand_id)[0].summary == "other"


def test_activity_event_rejects_unknown_operation(brand):
    with pytest.raises(ValueError):
        ActivityEvent("now", brand.brand_id, "write", "summary")


def test_activity_event_summary_omits_urls_and_redacts_key_prefixes(brand):
    url_event = new_event(brand.brand_id, "security", "Request failed at https://user:pass@example.invalid/?api_key=abc")
    key_event = new_event(brand.brand_id, "security", "Request failed with hsk_super-secret-value")
    assert url_event.summary == "[url omitted]"
    assert "hsk_super-secret-value" not in key_event.summary


def test_store_logs_sanitized_diagnostic_warning_on_recall_and_reflect_failure(tmp_path, brand, caplog):
    store, fake, _ = make_store(tmp_path, brand)
    fake.failures["recall"] = 2
    fake.failures["reflect"] = 2

    with caplog.at_level("WARNING", logger="cia.memory.store"):
        with pytest.raises(MemoryUnavailable):
            store.recall(brand, "sensitive query")
        with pytest.raises(MemoryUnavailable):
            store.reflect(brand, "sensitive reflect query")

    messages = "\n".join(record.getMessage() for record in caplog.records)
    assert "Hindsight recall failed for brand=growthcraft-saas: RuntimeError:" in messages
    assert "Hindsight reflect failed for brand=growthcraft-saas: RuntimeError:" in messages
    assert "[url omitted]" in messages
    assert "test-hindsight-key-value" not in messages
    assert "sensitive query" not in messages
    assert "sensitive reflect query" not in messages
    assert brand.bank_id not in messages


def test_recall_and_reflect_create_missing_bank_on_404_and_retry(tmp_path, brand):
    class _NotFound(RuntimeError):
        status = 404

    store, fake, _ = make_store(tmp_path, brand)
    original_recall = fake.recall
    original_reflect = fake.reflect
    recall_attempts = 0
    reflect_attempts = 0

    def recall_once_missing(**kwargs):
        nonlocal recall_attempts
        recall_attempts += 1
        if recall_attempts == 1:
            raise _NotFound("Bank not found")
        return original_recall(**kwargs)

    def reflect_once_missing(**kwargs):
        nonlocal reflect_attempts
        reflect_attempts += 1
        if reflect_attempts == 1:
            raise _NotFound("Bank not found")
        return original_reflect(**kwargs)

    fake.recall = recall_once_missing
    fake.reflect = reflect_once_missing

    assert store.recall(brand, "voice") == []
    refl = store.reflect(brand, "patterns")
    assert refl.ok
    assert len(fake.calls["create_bank"]) == 2
