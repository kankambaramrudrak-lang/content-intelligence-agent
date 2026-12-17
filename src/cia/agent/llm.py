"""Small Groq adapter that returns one bounded JSON chat response."""

from __future__ import annotations

from typing import Any

from groq import APIError, Groq, RateLimitError

from cia.config import Settings


class GroqUnavailable(RuntimeError):
    """A provider failure with a safe message and no request/credential details."""


class GroqChat:
    """Use the configured Groq model; the SDK handles its bounded retry policy."""

    def __init__(self, settings: Settings, *, client: Any | None = None) -> None:
        self.model = settings.groq_model
        self._owns_client = client is None
        self._client = client if client is not None else Groq(api_key=settings.groq_api_key, max_retries=2)

    def __enter__(self) -> "GroqChat":
        return self

    def __exit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        self.close()

    def close(self) -> None:
        if self._owns_client:
            close = getattr(self._client, "close", None)
            if callable(close):
                close()
            self._owns_client = False

    def generate_json(self, system_prompt: str, user_prompt: str) -> str:
        request: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "response_format": {"type": "json_object"},
            "max_completion_tokens": 1_024,
        }
        if self.model.startswith("openai/gpt-oss"):
            request["reasoning_effort"] = "low"
        try:
            response = self._client.chat.completions.create(**request)
        except RateLimitError:
            raise GroqUnavailable("The strategist is rate limited. Please try again shortly.") from None
        except APIError:
            raise GroqUnavailable("The language model is unavailable. Please try again later.") from None
        except Exception:
            # Keep SDK details private because provider errors may include request metadata.
            raise GroqUnavailable("The language model could not complete this request.") from None

        choices = getattr(response, "choices", None) or []
        if not choices:
            raise GroqUnavailable("The language model returned an incomplete response.")
        choice = choices[0]
        message = getattr(choice, "message", None)
        content = getattr(message, "content", None)
        if getattr(choice, "finish_reason", None) == "length" or not isinstance(content, str) or not content.strip():
            raise GroqUnavailable("The language model returned an incomplete response.")
        return content
