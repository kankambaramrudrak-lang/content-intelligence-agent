"""A bounded activity feed that records operation outcomes without memory text."""

from __future__ import annotations

import json
import re
import threading
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


_ALLOWED_OPS = {"retain", "recall", "reflect", "bank", "security"}
_SENSITIVE_NAME = re.compile(r"key|token|secret|password|content|memory|text|bank|url", re.I)
_TOKEN = re.compile(r"\b(?:hsk|gsk)_[A-Za-z0-9_-]+\b")
_QUERY_SECRET = re.compile(r"(?i)(api[_-]?key|access[_-]?token|password|secret)=([^&\s]+)")


def _safe_value(value: Any, depth: int = 0) -> Any:
    if depth > 3:
        return "[omitted]"
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        if "://" in value:
            return "[url omitted]"
        safe = _TOKEN.sub("[redacted]", value[:300])
        return _QUERY_SECRET.sub(r"\1=[redacted]", safe)
    if isinstance(value, (list, tuple)):
        return [_safe_value(item, depth + 1) for item in value[:20]]
    if isinstance(value, dict):
        return {
            str(key)[:80]: _safe_value(item, depth + 1)
            for key, item in list(value.items())[:20]
            if not _SENSITIVE_NAME.search(str(key))
        }
    return str(type(value).__name__)


@dataclass(frozen=True)
class ActivityEvent:
    ts: str
    brand_id: str
    op: str
    summary: str
    count: int | None = None
    ok: bool = True
    detail: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.op not in _ALLOWED_OPS:
            raise ValueError("Unknown memory activity operation.")
        safe_summary = _safe_value(self.summary)
        object.__setattr__(self, "summary", safe_summary if isinstance(safe_summary, str) else "[omitted]")
        object.__setattr__(self, "detail", _safe_value(self.detail))

    def as_dict(self) -> dict[str, Any]:
        return {
            "ts": self.ts,
            "brand_id": self.brand_id,
            "op": self.op,
            "summary": self.summary,
            "count": self.count,
            "ok": self.ok,
            "detail": self.detail,
        }


def new_event(
    brand_id: str, op: str, summary: str, *, count: int | None = None,
    ok: bool = True, detail: dict[str, Any] | None = None
) -> ActivityEvent:
    return ActivityEvent(
        ts=datetime.now(timezone.utc).isoformat(), brand_id=brand_id,
        op=op, summary=summary[:300], count=count, ok=ok, detail=detail or {}
    )


class ActivityLog:
    """Keep recent events in memory and append safe JSON lines for the UI."""

    def __init__(self, path: str | Path = "data/private/activity.jsonl", capacity: int = 500):
        self.path = Path(path)
        self._events: deque[ActivityEvent] = deque(maxlen=min(500, max(1, capacity)))
        self._lock = threading.Lock()

    def add(self, event: ActivityEvent) -> None:
        with self._lock:
            self._events.append(event)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(event.as_dict(), ensure_ascii=False) + "\n")

    def for_brand(self, brand_id: str, limit: int = 50) -> list[ActivityEvent]:
        with self._lock:
            events = [event for event in self._events if event.brand_id == brand_id]
        return events[-max(0, limit):] if limit else []
