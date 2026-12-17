from __future__ import annotations

import os
import time
import uuid
from pathlib import Path
from types import MappingProxyType

import pytest
from dotenv import load_dotenv

from cia.brands import BrandAccessError, Registry
from cia.config import Settings
from cia.memory.activity import ActivityLog
from cia.memory.store import MemoryStore


pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(os.environ.get("RUN_LIVE") != "1", reason="set RUN_LIVE=1 to use Hindsight Cloud"),
]


def test_live_brand_isolation_and_sdk_observations(tmp_path):
    root = Path(__file__).resolve().parents[1]
    load_dotenv(root / ".env")
    required = ("HINDSIGHT_BASE_URL", "HINDSIGHT_API_KEY")
    missing = [name for name in required if not os.environ.get(name) or os.environ[name].startswith("PUT_")]
    if missing:
        pytest.fail("Missing required live setting(s): " + ", ".join(missing))

    settings = Settings(
        hindsight_base_url=os.environ["HINDSIGHT_BASE_URL"],
        hindsight_api_key=os.environ["HINDSIGHT_API_KEY"],
        groq_api_key="unused-in-step-2",
        registry_path=tmp_path / "registry.json",
        demo_agencies=MappingProxyType({"growthcraft": "live", "otheragency": "live"}),
    )
    registry = Registry(settings=settings)
    activity = ActivityLog(tmp_path / "activity.jsonl")
    store = MemoryStore(activity=activity, settings=settings)
    names = ("saas", "fitness", "retail")
    contexts = {
        "saas": registry.resolve("growthcraft", "saas"),
        "fitness": registry.resolve("growthcraft", "fitness"),
        "retail": registry.resolve("otheragency", "retail"),
    }
    canaries = {name: f"CANARY-{name.upper()}-{uuid.uuid4().hex[:10]}" for name in names}
    topics = {
        "saas": "B2B software customer onboarding carousel",
        "fitness": "strength training member transformation video",
        "retail": "seasonal home goods product display",
    }
    created = []
    try:
        for name in names:
            ctx = contexts[name]
            store.ensure_bank(ctx)
            created.append(ctx)

        # The handoff asks whether creating the same bank twice is idempotent.
        try:
            store.ensure_bank(contexts["saas"])
            duplicate_succeeded = True
        except Exception:
            duplicate_succeeded = False
        print(f"create_bank twice on same id: second call succeeded={duplicate_succeeded}")

        elapsed = {}
        for name in names:
            sentence = (
                f"The exact campaign tracking code is {canaries[name]}. Preserve that literal "
                f"code verbatim. The {name} brand published {topics[name]} content; "
                f"the tracking code {canaries[name]} identifies this campaign."
            )
            store.retain(contexts[name], sentence, kind="live-test")
            started = time.monotonic()
            assert store.wait_until_recallable(
                contexts[name], f"{canaries[name]} {topics[name]}", timeout_s=60
            ), f"own canary did not become recallable for {name} within 60 seconds"
            own = []
            while time.monotonic() - started <= 60:
                own = store.recall(contexts[name], f"{canaries[name]} {topics[name]}")
                if any(canaries[name].casefold() in item.text.casefold() for item in own):
                    break
                time.sleep(5)
            assert any(canaries[name].casefold() in item.text.casefold() for item in own), (
                f"literal canary was not returned for {name} within 60 seconds"
            )
            elapsed[name] = round(time.monotonic() - started, 2)
            assert all(f"brand:{contexts[name].brand_id}" in item.tags for item in own)
            print(f"own canary recall {name}: results={len(own)}, literal_canary_found=True")
        print(f"seconds until own canary recallable: {elapsed}")

        # Every cross-brand direction is checked; this covers both same- and cross-agency pairs.
        pair_count = 0
        for active_name in names:
            ctx = contexts[active_name]
            active_tag = f"brand:{ctx.brand_id}"
            for other_name in names:
                if active_name == other_name:
                    continue
                items = store.recall(
                    ctx, f"{canaries[other_name]} {topics[other_name]}", max_items=8
                )
                assert all(active_tag in item.tags for item in items)
                assert all(canaries[other_name] not in item.text for item in items)
                pair_count += 1
        print(f"ordered cross-brand pairs passed: {pair_count}/6")
        assert pair_count == 6

        with pytest.raises(BrandAccessError):
            registry.resolve("otheragency", "saas")
        print("cross-agency registry check passed")

        # Probe both strict filters using a tag that no retained item has.
        client = store._get_client()
        strict_counts = {}
        for mode in ("any_strict", "all_strict"):
            try:
                response = client.recall(
                    bank_id=contexts["saas"].bank_id,
                    query=f"{canaries['saas']} customer onboarding",
                    tags=["brand:step2-wrong-tag"],
                    tags_match=mode,
                )
                strict_counts[mode] = len(response.results)
            except Exception as exc:
                strict_counts[mode] = f"error:{type(exc).__name__}"
        print(f"wrong-tag result counts for strict modes: {strict_counts}")
        assert strict_counts == {"any_strict": 0, "all_strict": 0}
    finally:
        for ctx in created:
            try:
                store.delete_bank(ctx)
            except Exception:
                pass
        store.close()
