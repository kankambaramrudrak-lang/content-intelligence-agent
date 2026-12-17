import pytest

from cia.brands import Registry
from cia.data.metrics import summarize_performance
from cia.data.validate import validate_csv
from cia.memory.store import MemoryStore
from scripts.seed_demo import SeedDataError, seed_demo
from demo_data.generate_demo_data import generate_rows, write_demo_csvs
from fakes import FakeHindsight


def test_generator_is_deterministic_and_contains_planted_brand_patterns(tmp_path):
    assert generate_rows("saas") == generate_rows("saas")
    assert generate_rows("fitness") == generate_rows("fitness")
    assert generate_rows("fashion") == generate_rows("fashion")

    expected = {
        "saas": ("customer-story-carousel", "text-post", "product-updates"),
        "fitness": ("transformation-reel", "generic-tip", "generic-workout-tips"),
        "fashion": ("behind-the-scenes-reel", "product-shot", "new-arrivals"),
    }
    write_demo_csvs(tmp_path)
    for slug, (winning_format, comparison_format, overused_topic) in expected.items():
        rows = generate_rows(slug)
        assert len(rows) == 30
        assert sum(row["content_format"] == winning_format for row in rows) == 10
        assert sum(row["topic"] == overused_topic for row in rows) == 18
        assert {row["platform"] for row in rows} == {"linkedin", "instagram"}
        raw_path = tmp_path / f"{slug}.csv"
        result = validate_csv(raw_path.read_bytes(), raw_path.name, expected_brand_id=f"growthcraft-{slug}")
        summaries = summarize_performance(result.rows)
        by_key = {(item.platform, item.content_format): item.median_engagement_rate for item in summaries}
        for platform in ("linkedin", "instagram"):
            assert by_key[(platform, winning_format)] > by_key[(platform, comparison_format)]


def test_seed_validates_then_routes_only_through_registry_contexts(tmp_path, settings):
    data_dir = tmp_path / "data"
    write_demo_csvs(data_dir)
    registry = Registry(tmp_path / "registry.json", settings)
    fake = FakeHindsight()
    store = MemoryStore(client=fake, settings=settings)

    report = seed_demo(registry=registry, store=store, data_dir=data_dir)

    assert set(report) == {"saas", "fitness", "fashion"}
    assert all(report[slug]["posts"] == 30 for slug in report)
    assert all(report[slug]["summaries"] == 6 for slug in report)
    bank_ids = {ctx.bank_id for ctx in [registry.resolve("growthcraft", slug) for slug in report]}
    create_bank_ids = {call["bank_id"] for call in fake.calls["create_bank"]}
    assert create_bank_ids == bank_ids
    retained = fake.calls["retain_batch"]
    assert {call["bank_id"] for call in retained} == bank_ids
    brand_ids_by_bank = {
        registry.resolve("growthcraft", slug).bank_id: registry.resolve("growthcraft", slug).brand_id
        for slug in report
    }
    for call in retained:
        for item in call["items"]:
            assert f"brand:{brand_ids_by_bank[call['bank_id']]}" in item["tags"]
            assert item["content"]


def test_seed_rejects_invalid_demo_file_before_any_memory_write(tmp_path, settings):
    data_dir = tmp_path / "data"
    write_demo_csvs(data_dir)
    (data_dir / "fitness.csv").write_text("not,a,valid,header\n", encoding="utf-8")
    fake = FakeHindsight()
    store = MemoryStore(client=fake, settings=settings)
    registry = Registry(tmp_path / "registry.json", settings)

    with pytest.raises(SeedDataError):
        seed_demo(registry=registry, store=store, data_dir=data_dir)
    assert fake.calls == {}


def test_demo_csv_files_pass_normal_validation(tmp_path):
    paths = write_demo_csvs(tmp_path)
    for path in paths:
        result = validate_csv(path.read_bytes(), path.name, expected_brand_id=f"growthcraft-{path.stem}")
        assert result.ok
        assert not result.warnings
        assert len(result.rows) == 30
