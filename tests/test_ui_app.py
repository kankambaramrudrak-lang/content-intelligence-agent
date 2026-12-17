"""Offline Streamlit AppTest suite for login, brand switching, tabs, and error states."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from cia.agent.llm import GroqUnavailable
from cia.memory.store import MemoryStore, MemoryUnavailable
from tests.fakes import FakeHindsight, result as fake_result


_APP_PATH = str(Path(__file__).resolve().parents[1] / "app.py")


def _configure_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HINDSIGHT_BASE_URL", "https://example.invalid")
    monkeypatch.setenv("HINDSIGHT_API_KEY", "hsk_secret_do_not_show")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_secret_do_not_show")
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-120b")
    monkeypatch.setenv("CIA_REGISTRY_PATH", str(tmp_path / "registry.json"))
    monkeypatch.setenv("DEMO_AGENCY_GROWTHCRAFT_PASSWORD", "gc-demo-pass")
    monkeypatch.setenv("DEMO_AGENCY_OTHER_PASSWORD", "other-demo-pass")


def _all_text(at: AppTest) -> str:
    parts: list[str] = []
    for bucket in (at.markdown, at.caption, at.info, at.warning, at.error, at.success, at.title, at.subheader):
        for item in bucket:
            parts.append(str(item.value))
    return "\n".join(parts)


def test_login_failure_and_success_and_brand_switch(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _configure_env(monkeypatch, tmp_path)
    at = AppTest.from_file(_APP_PATH, default_timeout=10).run()
    assert not at.exception
    assert "Agency Sign In" in _all_text(at)

    # Wrong password keeps user on login gate with generic error.
    at.text_input[0].set_value("wrong")
    at.button[0].click().run()
    assert any("incorrect" in str(err.value).lower() for err in at.error)

    # Valid login opens SaaS workspace and never exposes secrets or bank IDs.
    at.text_input[0].set_value("gc-demo-pass")
    at.button[0].click().run()
    assert not at.exception
    text = _all_text(at)
    assert "GrowthCraft Media" in text or any("GrowthCraft" in str(m.value) for m in at.sidebar.markdown)
    assert "hsk_secret_do_not_show" not in text
    assert "gsk_secret_do_not_show" not in text
    assert "cia-growthcraft-saas-" not in text

    # Load bundled demo data for SaaS, then switch to Fitness (which starts empty).
    load_btn = next(btn for btn in at.sidebar.button if "Load Bundled Demo Data" in btn.label)
    load_btn.click().run()
    assert not at.exception
    assert any(m.value == "30" for m in at.metric)

    at.sidebar.radio[0].set_value("fitness").run()
    assert not at.exception
    assert any(m.value == "0" for m in at.metric)


def test_strategist_and_reflection_render_evidence_assumptions_and_inference(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _configure_env(monkeypatch, tmp_path)
    fake_hindsight = FakeHindsight()
    fake_hindsight.recall_results = [
        fake_result(
            "mem-voice-1",
            "Use clear, practical customer proof.",
            tags=["brand:growthcraft-saas", "kind:profile"],
        )
    ]

    class _FakeGroq:
        def __init__(self, settings) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def generate_json(self, system_prompt: str, user_prompt: str) -> str:
            return json.dumps({
                "recommendations": [
                    {"area": "topic", "suggestion": "Highlight customer stories.", "evidence_ids": ["D01"], "assumptions": ["Case studies convert."]},
                    {"area": "format", "suggestion": "Run LinkedIn carousels.", "evidence_ids": ["D03"], "assumptions": ["Carousels boost saves."]},
                    {"area": "voice", "suggestion": "Keep copy practical and proof-led.", "evidence_ids": ["H01"], "assumptions": ["Voice consistency aids recall."]},
                    {"area": "gap", "suggestion": "Test onboarding checklists.", "evidence_ids": [], "assumptions": ["Untested topic for Q1."]},
                ]
            })

    import cia.ui.services as ui_services

    monkeypatch.setattr(
        ui_services,
        "MemoryStore",
        lambda **kw: MemoryStore(client=fake_hindsight, **kw),
    )
    monkeypatch.setattr(ui_services, "GroqChat", _FakeGroq)

    at = AppTest.from_file(_APP_PATH, default_timeout=10).run()
    at.text_input[0].set_value("gc-demo-pass")
    at.button[0].click().run()

    load_btn = next(btn for btn in at.sidebar.button if "Load Bundled Demo Data" in btn.label)
    load_btn.click().run()

    gen_btn = next(btn for btn in at.button if "Generate Strategy" in btn.label)
    gen_btn.click().run()
    assert not at.exception
    rendered = _all_text(at)
    assert "Verified Evidence" in rendered
    assert "Assumptions (Unverified)" in rendered
    assert "Use clear, practical customer proof." in rendered

    refl_btn = next(btn for btn in at.sidebar.button if "Run Hindsight Reflection" in btn.label)
    refl_btn.click().run()
    assert not at.exception
    rendered_after = _all_text(at)
    assert "Inference · Not Raw Fact" in rendered_after
    assert "A short reflection." in rendered_after


def test_provider_failures_render_gracefully(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _configure_env(monkeypatch, tmp_path)

    class _DownGroq:
        def __init__(self, settings) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def generate_json(self, system_prompt: str, user_prompt: str) -> str:
            raise GroqUnavailable("The strategist is rate limited. Please try again shortly.")

    fake_hindsight = FakeHindsight()
    fake_hindsight.failures["reflect"] = 5

    import cia.ui.services as ui_services

    monkeypatch.setattr(
        ui_services,
        "MemoryStore",
        lambda **kw: MemoryStore(client=fake_hindsight, **kw),
    )
    monkeypatch.setattr(ui_services, "GroqChat", _DownGroq)

    at = AppTest.from_file(_APP_PATH, default_timeout=10).run()
    at.text_input[0].set_value("gc-demo-pass")
    at.button[0].click().run()

    gen_btn = next(btn for btn in at.button if "Generate Strategy" in btn.label)
    gen_btn.click().run()
    assert not at.exception
    assert any("rate limited" in str(err.value).lower() for err in at.error)

    refl_btn = next(btn for btn in at.sidebar.button if "Run Hindsight Reflection" in btn.label)
    refl_btn.click().run()
    assert not at.exception
    assert any("memory service unavailable" in str(err.value).lower() for err in at.error)


def test_provenance_labels_and_retain_status_persist_across_brand_switches(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _configure_env(monkeypatch, tmp_path)
    at = AppTest.from_file(_APP_PATH, default_timeout=10).run()
    at.text_input[0].set_value("gc-demo-pass")
    at.button[0].click().run()

    # Fresh session explicitly shows NO DATASET LOADED.
    assert "DATA SOURCE: NO DATASET LOADED" in _all_text(at)

    # Loading bundled demo data explicitly labels SYNTHETIC DEMO DATA.
    load_btn = next(btn for btn in at.sidebar.button if "Load Bundled Demo Data" in btn.label)
    load_btn.click().run()
    text_saas = _all_text(at)
    assert "DATA SOURCE: SYNTHETIC DEMO DATA" in text_saas
    assert "saas.csv" in text_saas

    # Switching to Fitness resets provenance indicator to NO DATASET LOADED.
    at.sidebar.radio[0].set_value("fitness").run()
    text_fitness = _all_text(at)
    assert "DATA SOURCE: NO DATASET LOADED" in text_fitness
    assert "saas.csv" not in text_fitness
