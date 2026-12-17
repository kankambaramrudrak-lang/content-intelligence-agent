from __future__ import annotations

import pytest

from cia.config import ConfigError, get_settings


def set_all(monkeypatch):
    values = {
        "HINDSIGHT_BASE_URL": "https://memory.example",
        "HINDSIGHT_API_KEY": "hsk_private_test_value",
        "GROQ_API_KEY": "gsk_private_test_value",
        "DEMO_AGENCY_GROWTHCRAFT_PASSWORD": "growth-private-password",
        "DEMO_AGENCY_OTHER_PASSWORD": "other-private-password",
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    return values


def test_missing_required_setting_names_variable_only(monkeypatch):
    set_all(monkeypatch)
    monkeypatch.setattr("cia.config.load_dotenv", lambda *_args, **_kwargs: None)
    monkeypatch.delenv("GROQ_API_KEY")

    with pytest.raises(ConfigError) as exc:
        get_settings()

    assert "GROQ_API_KEY" in str(exc.value)
    assert "gsk_private_test_value" not in str(exc.value)


def test_placeholder_required_setting_is_rejected(monkeypatch):
    set_all(monkeypatch)
    monkeypatch.setenv("HINDSIGHT_API_KEY", "PUT_KEY_HERE")
    with pytest.raises(ConfigError, match="HINDSIGHT_API_KEY"):
        get_settings()


def test_settings_repr_and_str_hide_all_secret_values(monkeypatch):
    secrets = set_all(monkeypatch)
    settings = get_settings()
    rendered = repr(settings) + str(settings)
    for name, secret in secrets.items():
        if name == "HINDSIGHT_BASE_URL":
            continue
        assert secret not in rendered
    assert "memory.example" not in rendered


def test_settings_are_frozen(monkeypatch):
    set_all(monkeypatch)
    settings = get_settings()
    with pytest.raises((AttributeError, TypeError)):
        settings.groq_model = "changed"
