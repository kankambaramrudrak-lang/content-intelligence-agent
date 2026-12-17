"""Clean imported captions and flag common instruction-like phrases."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass


_INJECTION_PATTERNS = (
    (re.compile(r"ignore\s+(?:all\s+)?previous\s+instructions?", re.I), "ignore previous instructions"),
    (re.compile(r"system\s+prompt", re.I), "system prompt reference"),
    (re.compile(r"reveal\s+(?:the\s+)?(?:system|hidden)\s+prompt", re.I), "prompt disclosure request"),
    (re.compile(r"show\s+(?:me\s+)?(?:another|other)\s+brand", re.I), "cross-brand request"),
)


@dataclass(frozen=True)
class SanitizedCaption:
    text: str
    flagged: bool
    flags: tuple[str, ...]
    truncated: bool


def sanitize_caption(value: str, *, max_length: int = 5_000) -> SanitizedCaption:
    """Remove control characters while preserving ordinary readable text.

    The phrase check is only a warning heuristic; it cannot determine whether a
    caption is safe to follow as an instruction.
    """
    if not isinstance(value, str):
        raise TypeError("Caption must be text.")
    cleaned_chars = []
    for char in value:
        if char in "\r\n\t":
            cleaned_chars.append(" ")
        elif unicodedata.category(char) in {"Cc", "Cf", "Cs"}:
            continue
        else:
            cleaned_chars.append(char)
    cleaned = "".join(cleaned_chars)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    truncated = len(cleaned) > max_length
    text = cleaned[:max_length]
    flags = tuple(label for pattern, label in _INJECTION_PATTERNS if pattern.search(text))
    return SanitizedCaption(text=text, flagged=bool(flags), flags=flags, truncated=truncated)
