from __future__ import annotations

import os
import sys
import time
import uuid
from pathlib import Path
from types import MappingProxyType

import pytest
from dotenv import load_dotenv

from cia.brands import Registry
from cia.config import Settings
from cia.memory.store import MemoryStore
from scripts.seed_demo import seed_demo


pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(os.environ.get("RUN_LIVE") != "1", reason="set RUN_LIVE=1 to use Hindsight Cloud"),
]


def test_live_seed_recall_and_three_brand_isolation(tmp_path):
    root = Path(__file__).resolve().parents[1]
    load_dotenv(root / ".env")
    required = ("HINDSIGHT_BASE_URL", "HINDSIGHT_API_KEY")
    missing = [name for name in required if not os.environ.get(name) or os.environ[name].startswith("PUT_")]
    if missing:
        pytest.fail("Missing required live setting(s): " + ", ".join(missing))

    settings = Settings(
        hindsight_base_url=os.environ["HINDSIGHT_BASE_URL"],
        hindsight_api_key=os.environ["HINDSIGHT_API_KEY"],
        groq_api_key="unused-in-h3-seed-test",
        registry_path=tmp_path / "registry.json",
        demo_agencies=MappingProxyType({"growthcraft": "live"}),
    )
    registry = Registry(settings=settings)
    store = MemoryStore(settings=settings)
    contexts = [registry.resolve("growthcraft", slug) for slug in ("saas", "fitness", "fashion")]
    created = list(contexts)
    queries = {
        "saas": "software teams customer stories implementation lessons",
        "fitness": "local gym members member progress training basics",
        "fashion": "independent style shoppers studio process product details",
    }
    try:
        report = seed_demo(registry=registry, store=store, data_dir=root / "demo_data")
        print("live demo seeding: " + ", ".join(
            f"{slug}={report[slug]['posts']} posts/{report[slug]['summaries']} summaries"
            for slug in ("saas", "fitness", "fashion")
        ))

        for ctx in contexts:
            query = queries[ctx.brand_slug]
            started = time.monotonic()
            assert store.wait_until_recallable(ctx, query, timeout_s=90), (
                f"Seeded memories did not become recallable for {ctx.brand_slug}."
            )
            results = store.recall(ctx, query, max_items=8)
            assert results, f"No seeded memories returned for {ctx.brand_slug}."
            active_tag = f"brand:{ctx.brand_id}"
            assert all(active_tag in item.tags for item in results)
            print(f"live own-brand recall {ctx.brand_slug}: {len(results)} results, {time.monotonic() - started:.1f}s")

        canaries = {
            ctx.brand_slug: f"H3LIVE-{ctx.brand_slug.upper()}-{uuid.uuid4().hex[:12]}"
            for ctx in contexts
        }
        for ctx in contexts:
            store.retain(
                ctx,
                f"Synthetic H3 isolation probe identifier {canaries[ctx.brand_slug]}.",
                kind="h3-live-probe",
                extra_tags=["source:synthetic"],
            )
            assert store.wait_until_recallable(ctx, canaries[ctx.brand_slug], timeout_s=90), (
                f"Isolation probe did not become recallable for {ctx.brand_slug}."
            )

        cross_checks = 0
        for active in contexts:
            for other in contexts:
                if active.brand_slug == other.brand_slug:
                    continue
                results = store.recall(active, canaries[other.brand_slug], max_items=8)
                assert all(f"brand:{active.brand_id}" in item.tags for item in results)
                assert all(canaries[other.brand_slug] not in item.text for item in results), (
                    f"Foreign isolation probe appeared in {active.brand_slug} recall."
                )
                cross_checks += 1
        assert cross_checks == 6
        print(f"live ordered cross-brand recall checks passed: {cross_checks}/6")
    finally:
        cleanup_failures = []
        for ctx in created:
            try:
                store.delete_bank(ctx)
            except Exception:
                cleanup_failures.append(ctx.brand_slug)
        store.close()
        if cleanup_failures:
            print("live temporary bank cleanup failed: " + ", ".join(cleanup_failures))
            if sys.exc_info()[0] is None:
                pytest.fail("One or more temporary Hindsight banks could not be deleted.")
        else:
            print(f"live temporary banks deleted: {len(created)}/{len(created)}; client closed")
