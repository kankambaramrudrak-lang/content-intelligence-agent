"""Offline unit tests for UI state, services, and cross-brand/agency isolation."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

from cia.agent.strategist import EvidenceFact, Recommendation, StrategistResult
from cia.brands import AuthError, BrandAccessError, Registry
from cia.config import Settings, get_settings
from cia.data.schema import PostRecord
from cia.memory.activity import ActivityLog
from cia.memory.store import MemoryStore, MemoryUnavailable
from cia.ui.services import (
    build_dashboard_summary,
    has_bundled_demo,
    load_bundled_demo,
    resolve_brand_context,
    retain_validated_posts,
    run_brand_reflection,
    run_strategy_request,
    validate_uploaded_csv,
)
from cia.ui.state import (
    ACTIVE_BRAND_SLUG,
    AUTH_AGENCY_ID,
    clear_session_state,
    get_activity_log,
    get_brand_posts,
    get_brand_reflection,
    get_brand_strategy,
    init_session_state,
    set_authenticated_agency,
    set_brand_posts,
    set_brand_reflection,
    set_brand_strategy,
)
from tests.fakes import FakeHindsight, result as fake_result


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        hindsight_base_url="https://example.invalid",
        hindsight_api_key="hsk_test_secret_value",
        groq_api_key="gsk_test_secret_value",
        groq_model="openai/gpt-oss-120b",
        registry_path=tmp_path / "registry.json",
        demo_agencies={
            "growthcraft": "gc-pass",
            "otheragency": "other-pass",
        },
    )


class _FakeGroq:
    def __init__(self, payload: str | Exception) -> None:
        self._payload = payload
        self.closed = False

    def __enter__(self) -> "_FakeGroq":
        return self

    def __exit__(self, *args) -> None:
        self.close()

    def close(self) -> None:
        self.closed = True

    def generate_json(self, system_prompt: str, user_prompt: str) -> str:
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


def test_auth_and_brand_resolution_isolation(tmp_path: Path) -> None:
    registry = Registry(settings=_settings(tmp_path))
    assert registry.login("growthcraft", "gc-pass") == "GrowthCraft Media"
    with pytest.raises(AuthError):
        registry.login("growthcraft", "wrong-pass")

    ctx = resolve_brand_context(registry, "growthcraft", "saas")
    assert ctx.brand_id == "growthcraft-saas"

    with pytest.raises(BrandAccessError):
        resolve_brand_context(registry, "growthcraft", "retail")
    with pytest.raises(BrandAccessError):
        resolve_brand_context(registry, "otheragency", "saas")


def test_session_state_isolates_brands_and_clears_on_logout(tmp_path: Path) -> None:
    state: dict = {}
    init_session_state(state)
    set_authenticated_agency(
        state,
        agency_id="growthcraft",
        agency_name="GrowthCraft Media",
        default_brand="saas",
    )
    assert state[AUTH_AGENCY_ID] == "growthcraft"
    assert state[ACTIVE_BRAND_SLUG] == "saas"

    post = PostRecord(
        post_id="p1",
        platform="linkedin",
        published_date=date(2026, 1, 10),
        caption="SaaS launch post",
        content_format="carousel",
        brand_id="growthcraft-saas",
    )
    set_brand_posts(state, "growthcraft", "saas", (post,))
    assert len(get_brand_posts(state, "growthcraft", "saas")) == 1
    assert len(get_brand_posts(state, "growthcraft", "fitness")) == 0
    assert len(get_brand_posts(state, "otheragency", "saas")) == 0

    clear_session_state(state)
    assert state.get(AUTH_AGENCY_ID) is None
    assert get_brand_posts(state, "growthcraft", "saas") == ()


def test_bundled_demo_detection_and_csv_brand_assignment(tmp_path: Path) -> None:
    assert has_bundled_demo("saas")
    assert has_bundled_demo("fitness")
    assert has_bundled_demo("fashion")
    assert not has_bundled_demo("retail")

    registry = Registry(settings=_settings(tmp_path))
    demo = load_bundled_demo(registry, "growthcraft", "saas")
    assert demo.ok
    assert len(demo.rows) == 30
    assert all(row.brand_id == "growthcraft-saas" for row in demo.rows)

    with pytest.raises(FileNotFoundError):
        load_bundled_demo(registry, "otheragency", "retail")

    # CSV supplying a foreign brand_id is rejected rather than trusted.
    foreign_csv = (
        "post_id,platform,published_date,caption,content_format,brand_id\n"
        "p1,linkedin,2026-01-05,Hello world,text-post,growthcraft-fitness\n"
    )
    rejected = validate_uploaded_csv(registry, "growthcraft", "saas", foreign_csv, "upload.csv")
    assert not rejected.ok


def test_dashboard_summary_handles_empty_and_demo_data(tmp_path: Path) -> None:
    empty = build_dashboard_summary(())
    assert empty.post_count == 0
    assert empty.top_format_ratio is None

    registry = Registry(settings=_settings(tmp_path))
    demo = load_bundled_demo(registry, "growthcraft", "saas")
    summary = build_dashboard_summary(demo.rows)
    assert summary.post_count == 30
    assert summary.known_rate_count == 30
    assert summary.top_format_ratio is not None
    assert "customer-story-carousel" in summary.top_format_label


def test_retain_strategy_and_reflection_use_resolved_context_and_log_activity(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    registry = Registry(settings=settings)
    activity = ActivityLog(path=tmp_path / "activity.jsonl")
    fake_hindsight = FakeHindsight()
    demo = load_bundled_demo(registry, "growthcraft", "saas")

    n_posts, n_summaries = retain_validated_posts(
        registry,
        "growthcraft",
        "saas",
        demo.rows,
        settings=settings,
        activity=activity,
        store_factory=lambda **kw: MemoryStore(client=fake_hindsight, **kw),
    )
    assert n_posts == 30
    assert n_summaries > 0
    assert len(fake_hindsight.calls["create_bank"]) == 1
    assert len(fake_hindsight.calls["retain_batch"]) == 2
    assert fake_hindsight.closed

    ctx = resolve_brand_context(registry, "growthcraft", "saas")
    fake_hindsight.recall_results = [
        fake_result("mem-1", "Brand voice is practical and customer-focused.", tags=[f"brand:{ctx.brand_id}", "kind:profile"]),
    ]
    payload = json.dumps({
        "recommendations": [
            {"area": "topic", "suggestion": "Focus on customer stories.", "evidence_ids": ["D01"], "assumptions": ["Buyers prefer proof."]},
            {"area": "format", "suggestion": "Prioritize carousels on LinkedIn.", "evidence_ids": ["D03"], "assumptions": ["Carousels hold attention."]},
            {"area": "voice", "suggestion": "Keep tone practical and customer-focused.", "evidence_ids": ["H01"], "assumptions": ["Consistent voice builds trust."]},
            {"area": "gap", "suggestion": "Add onboarding walkthroughs.", "evidence_ids": [], "assumptions": ["Onboarding posts are untested."]},
        ]
    })
    res = run_strategy_request(
        registry,
        "growthcraft",
        "saas",
        demo.rows,
        "What should we post next week?",
        settings=settings,
        activity=activity,
        store_factory=lambda **kw: MemoryStore(client=fake_hindsight, **kw),
        llm_factory=lambda **kw: _FakeGroq(payload),
    )
    assert isinstance(res, StrategistResult)
    assert res.memory_status == "available"
    assert any(fact.source == "hindsight memory" for fact in res.evidence)

    refl = run_brand_reflection(
        registry,
        "growthcraft",
        "saas",
        settings=settings,
        activity=activity,
        store_factory=lambda **kw: MemoryStore(client=fake_hindsight, **kw),
    )
    assert refl.ok
    assert refl.based_on_count == 2

    # Activity is scoped to growthcraft-saas and invisible to fitness.
    assert len(activity.for_brand("growthcraft-saas")) >= 4
    assert activity.for_brand("growthcraft-fitness") == []


def test_reflection_handles_memory_unavailable(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    registry = Registry(settings=settings)
    fake_hindsight = FakeHindsight()
    fake_hindsight.failures["reflect"] = 5

    with pytest.raises(MemoryUnavailable):
        run_brand_reflection(
            registry,
            "growthcraft",
            "saas",
            settings=settings,
            store_factory=lambda **kw: MemoryStore(client=fake_hindsight, **kw),
        )


def test_ui_modules_do_not_import_provider_sdks() -> None:
    root = Path(__file__).resolve().parents[1]
    ui_files = [root / "app.py", *(root / "src" / "cia" / "ui").glob("*.py")]
    for path in ui_files:
        text = path.read_text(encoding="utf-8")
        assert "hindsight_client" not in text, f"{path} must not import hindsight_client"
        assert "from groq" not in text and "import groq" not in text, f"{path} must not import groq"


def test_get_settings_and_registry_login_from_env(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("HINDSIGHT_BASE_URL", "https://example.invalid")
    monkeypatch.setenv("HINDSIGHT_API_KEY", "hsk_test_secret_value")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_secret_value")
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-120b")
    monkeypatch.setenv("CIA_REGISTRY_PATH", str(tmp_path / "registry.json"))
    monkeypatch.setenv("DEMO_AGENCY_GROWTHCRAFT_PASSWORD", "gc-demo-pass")
    monkeypatch.setenv("DEMO_AGENCY_OTHER_PASSWORD", "other-demo-pass")

    settings = get_settings()
    registry = Registry(settings=settings)
    assert settings.registry_path == tmp_path / "registry.json"
    assert registry.login("growthcraft", "gc-demo-pass") == "GrowthCraft Media"
    with pytest.raises(AuthError):
        registry.login("growthcraft", "wrong")


def test_service_wrappers_resolve_module_factories_at_call_time(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import cia.ui.services as ui_services

    settings = _settings(tmp_path)
    registry = Registry(settings=settings)
    fake_hindsight = FakeHindsight()
    ctx = resolve_brand_context(registry, "growthcraft", "saas")
    fake_hindsight.recall_results = [
        fake_result("mem-1", "Practical voice.", tags=[f"brand:{ctx.brand_id}", "kind:profile"]),
    ]
    payload = json.dumps({
        "recommendations": [
            {"area": "topic", "suggestion": "Share customer stories.", "evidence_ids": ["D01"], "assumptions": ["Proof helps."]},
            {"area": "format", "suggestion": "Use carousels.", "evidence_ids": ["D01"], "assumptions": ["Carousels engage."]},
            {"area": "voice", "suggestion": "Keep tone practical.", "evidence_ids": ["H01"], "assumptions": ["Voice matters."]},
            {"area": "gap", "suggestion": "Test onboarding.", "evidence_ids": [], "assumptions": ["Untested."]},
        ]
    })

    monkeypatch.setattr(ui_services, "MemoryStore", lambda **kw: MemoryStore(client=fake_hindsight, **kw))
    monkeypatch.setattr(ui_services, "GroqChat", lambda **kw: _FakeGroq(payload))

    res = run_strategy_request(
        registry,
        "growthcraft",
        "saas",
        (),
        "What should we post?",
        settings=settings,
    )
    assert res.memory_status == "available"
    refl = run_brand_reflection(registry, "growthcraft", "saas", settings=settings)
    assert refl.ok


def test_csv_template_is_valid_against_validate_csv(tmp_path: Path) -> None:
    from cia.data.validate import validate_csv
    from cia.ui.services import build_csv_template

    template = build_csv_template()
    result = validate_csv(template, "content_template.csv", expected_brand_id="growthcraft-saas")
    assert result.ok
    assert len(result.rows) == 1
    assert result.rows[0].brand_id == "growthcraft-saas"


def test_provenance_and_retain_status_are_isolated_per_brand(tmp_path: Path) -> None:
    from cia.ui.state import (
        DataProvenance,
        get_brand_provenance,
        get_brand_retain_status,
        set_brand_retain_status,
    )

    state: dict = {}
    init_session_state(state)
    assert get_brand_provenance(state, "growthcraft", "saas").kind == "none"

    post = PostRecord(
        post_id="c1",
        platform="linkedin",
        published_date=date(2026, 2, 1),
        caption="Client launch",
        content_format="carousel",
        brand_id="growthcraft-saas",
    )
    set_brand_posts(
        state,
        "growthcraft",
        "saas",
        (post,),
        provenance=DataProvenance(
            kind="uploaded_csv",
            label="Uploaded Client CSV: client.csv",
            filename="client.csv",
            row_count=1,
            loaded_at_utc="2026-12-17 12:00:00 UTC",
        ),
    )
    set_brand_retain_status(
        state,
        "growthcraft",
        "saas",
        ok=True,
        message="Retained 1 post.",
    )

    assert get_brand_provenance(state, "growthcraft", "saas").kind == "uploaded_csv"
    assert get_brand_provenance(state, "growthcraft", "fitness").kind == "none"
    assert get_brand_retain_status(state, "growthcraft", "saas") is not None
    assert get_brand_retain_status(state, "growthcraft", "fitness") is None
