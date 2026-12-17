"""Strict validation of a Groq chat response. A successful HTTP call is NOT a successful LLM test."""
from __future__ import annotations

from typing import Any


def _get(obj: Any, name: str, default: Any = None) -> Any:
    return getattr(obj, name, default) if obj is not None else default


def validate_reply(resp: Any, expected: str = "groq-ok") -> tuple[bool, str]:
    """Return (ok, diagnostics). ok is True only if the reply is non-empty, complete and as expected."""
    choices = _get(resp, "choices") or []
    if not choices:
        return False, "response has no choices"
    choice = choices[0]
    msg = _get(choice, "message")
    content = _get(msg, "content")
    finish = _get(choice, "finish_reason")
    reasoning = _get(msg, "reasoning")
    usage = _get(resp, "usage")
    diag = (
        f"finish_reason={finish!r}; content_len={len(content) if isinstance(content, str) else None}; "
        f"reasoning_len={len(reasoning) if isinstance(reasoning, str) else None}; "
        f"completion_tokens={_get(usage, 'completion_tokens')}; content={content!r}"
    )
    if not isinstance(content, str) or not content.strip():
        hint = " (cut off by token limit: reasoning likely used the whole budget)" if finish == "length" else ""
        return False, f"EMPTY reply{hint}. {diag}"
    if finish == "length":
        return False, f"reply truncated by token limit. {diag}"
    if expected.lower() not in content.lower():
        return False, f"unexpected reply (wanted {expected!r}). {diag}"
    return True, diag
