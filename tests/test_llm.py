from __future__ import annotations

from types import SimpleNamespace

import pytest

from cia.agent.llm import GroqChat, GroqUnavailable


class FakeCompletions:
    def __init__(self, response=None, error=None):
        self.response = response or SimpleNamespace(
            choices=[SimpleNamespace(
                message=SimpleNamespace(content='{"recommendations":[]}'),
                finish_reason="stop",
            )]
        )
        self.error = error
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return self.response


def fake_client(completions):
    return SimpleNamespace(chat=SimpleNamespace(completions=completions))


def test_groq_uses_configured_model_json_mode_and_bounded_completion(settings):
    settings = settings.__class__(
        hindsight_base_url=settings.hindsight_base_url,
        hindsight_api_key=settings.hindsight_api_key,
        groq_api_key=settings.groq_api_key,
        groq_model="openai/gpt-oss-120b",
        registry_path=settings.registry_path,
        demo_agencies=settings.demo_agencies,
    )
    completions = FakeCompletions()
    llm = GroqChat(settings, client=fake_client(completions))

    answer = llm.generate_json("system rules", "bounded user data")

    assert answer == '{"recommendations":[]}'
    call = completions.calls[0]
    assert call["model"] == "openai/gpt-oss-120b"
    assert call["response_format"] == {"type": "json_object"}
    assert call["max_completion_tokens"] == 1_024
    assert call["reasoning_effort"] == "low"
    assert [message["role"] for message in call["messages"]] == ["system", "user"]


def test_groq_failure_is_reported_without_provider_error_details(settings):
    completions = FakeCompletions(error=RuntimeError("request contained a private credential"))
    llm = GroqChat(settings, client=fake_client(completions))

    with pytest.raises(GroqUnavailable, match="could not complete") as exc:
        llm.generate_json("rules", "request")
    assert "private credential" not in str(exc.value)


def test_rate_limit_is_reported_as_retry_later_without_provider_details(settings, monkeypatch):
    class FakeRateLimit(Exception):
        pass

    monkeypatch.setattr("cia.agent.llm.RateLimitError", FakeRateLimit)
    completions = FakeCompletions(error=FakeRateLimit("provider response details"))
    llm = GroqChat(settings, client=fake_client(completions))

    with pytest.raises(GroqUnavailable, match="rate limited") as exc:
        llm.generate_json("rules", "request")
    assert "provider response details" not in str(exc.value)


def test_empty_or_truncated_groq_response_is_rejected(settings):
    empty = FakeCompletions(response=SimpleNamespace(choices=[]))
    with pytest.raises(GroqUnavailable, match="incomplete"):
        GroqChat(settings, client=fake_client(empty)).generate_json("rules", "request")

    truncated = FakeCompletions(response=SimpleNamespace(choices=[SimpleNamespace(
        message=SimpleNamespace(content='{"partial":'), finish_reason="length"
    )]))
    with pytest.raises(GroqUnavailable, match="incomplete"):
        GroqChat(settings, client=fake_client(truncated)).generate_json("rules", "request")
