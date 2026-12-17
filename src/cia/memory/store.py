"""The only module that imports and calls the Hindsight Python client."""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from hindsight_client import Hindsight

from cia.brands import BrandContext
from cia.config import Settings, get_settings
from cia.memory.activity import ActivityLog, new_event


logger = logging.getLogger("cia.memory.store")
_URL_RE = re.compile(r"https?://\S+", re.I)
_TOKEN_RE = re.compile(r"\b(?:hsk|gsk|sk)-[A-Za-z0-9_-]+\b|\b(?:hsk|gsk)_[A-Za-z0-9_-]+\b")
_SECRET_KV_RE = re.compile(r"(?i)\b(api[_-]?key|access[_-]?token|authorization|bearer|password|secret)\s*[:=]\s*\S+")


def _safe_error_summary(exc: BaseException) -> str:
    """Return a short, credential-free exception summary for server terminal logs."""
    raw = str(exc)
    if not raw:
        return "(no message)"
    cleaned = _URL_RE.sub("[url omitted]", raw)
    cleaned = _TOKEN_RE.sub("[redacted]", cleaned)
    cleaned = _SECRET_KV_RE.sub(r"\1=[redacted]", cleaned)
    cleaned = " ".join(cleaned.split())
    return cleaned[:240]


class MemoryUnavailable(RuntimeError):
    """A generic service error that never includes SDK exception details."""

    def __init__(self) -> None:
        super().__init__("Memory service unavailable")


@dataclass(frozen=True)
class MemoryItem:
    id: str
    text: str
    type: str | None
    tags: list[str]
    document_id: str | None
    score: float | None


@dataclass(frozen=True)
class ReflectResult:
    text: str
    based_on_count: int | None
    ok: bool


_REFLECTION_QUALITY_GUIDANCE = (
    "Keep topic frequency (how often a topic appears) separate from performance (measured results). "
    "Frequency alone does not show that a topic is overused or saturated. Avoid strong conclusions "
    "unless at least five supporting posts are available; when evidence or metrics are missing, "
    "state that limitation.\n\nRequested reflection:\n"
)


class MemoryStore:
    """Expose memory operations that always require a registry-minted context."""

    def __init__(
        self,
        client: Any | None = None,
        activity: ActivityLog | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._client = client
        self._owns_client = client is None
        self._settings = settings
        self.activity = activity or ActivityLog()
        self._closed = False

    def __enter__(self) -> "MemoryStore":
        return self

    def __exit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        self.close()

    def _get_client(self) -> Any:
        if self._closed:
            raise MemoryUnavailable()
        if self._client is None:
            self._settings = self._settings or get_settings()
            self._client = Hindsight(
                base_url=self._settings.hindsight_base_url,
                api_key=self._settings.hindsight_api_key,
            )
        return self._client

    def close(self) -> None:
        """Close the one SDK client so its network session is not leaked."""
        if not self._closed and self._client is not None:
            close = getattr(self._client, "close", None)
            if callable(close):
                close()
        self._closed = True

    @staticmethod
    def _require_context(ctx: BrandContext) -> None:
        if not isinstance(ctx, BrandContext):
            raise TypeError("Memory operations require a BrandContext.")

    @staticmethod
    def _tags(ctx: BrandContext, kind: str, extra_tags: list[str] | None = None) -> list[str]:
        # Ignore caller-supplied brand tags so a call can never remove or replace its scope.
        requested = [tag for tag in (extra_tags or []) if isinstance(tag, str)]
        requested = [tag for tag in requested if not tag.startswith("brand:")]
        return list(dict.fromkeys([f"brand:{ctx.brand_id}", f"kind:{kind}", *requested]))

    def _event(
        self, ctx: BrandContext, op: str, summary: str, *, count: int | None = None,
        ok: bool = True, detail: dict[str, Any] | None = None
    ) -> None:
        self.activity.add(new_event(ctx.brand_id, op, summary, count=count, ok=ok, detail=detail))

    def ensure_bank(self, ctx: BrandContext, mission: str | None = None) -> None:
        self._require_context(ctx)
        try:
            self._get_client().create_bank(
                bank_id=ctx.bank_id,
                name=f"{ctx.agency_id} {ctx.brand_slug}",
                mission=mission or "Remember this brand's content history and preferences.",
            )
        except Exception as exc:
            logger.warning(
                "Hindsight bank setup failed for brand=%s: %s: %s",
                ctx.brand_id,
                type(exc).__name__,
                _safe_error_summary(exc),
            )
            self._event(ctx, "bank", "Bank setup failed", ok=False)
            raise MemoryUnavailable() from None
        self._event(ctx, "bank", "Brand memory bank ready")

    def retain(
        self,
        ctx: BrandContext,
        content: str,
        *,
        kind: str,
        extra_tags: list[str] | None = None,
        document_id: str | None = None,
        context: str | None = None,
        timestamp: datetime | str | None = None,
    ) -> None:
        self._require_context(ctx)
        tags = self._tags(ctx, kind, extra_tags)
        try:
            response = self._get_client().retain(
                bank_id=ctx.bank_id,
                content=content,
                tags=tags,
                document_id=document_id,
                context=context,
                timestamp=timestamp,
            )
            if not response.success:
                raise RuntimeError("Write was not accepted")
        except Exception as exc:
            logger.warning(
                "Hindsight retain failed for brand=%s kind=%s: %s: %s",
                ctx.brand_id,
                kind,
                type(exc).__name__,
                _safe_error_summary(exc),
            )
            self._event(ctx, "retain", "Memory retain failed", ok=False, detail={"kind": kind})
            raise MemoryUnavailable() from None
        self._event(ctx, "retain", "Memory retained", count=getattr(response, "items_count", 1), detail={"kind": kind})

    def retain_batch(self, ctx: BrandContext, items: list[dict], *, kind: str) -> int:
        self._require_context(ctx)
        tagged_items = []
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get("content"), str):
                self._event(ctx, "retain", "Memory batch rejected", count=0, ok=False, detail={"kind": kind})
                raise ValueError("Each memory item must have text content.")
            tagged_items.append({
                **item,
                "tags": self._tags(ctx, kind, item.get("tags")),
            })
        try:
            response = self._get_client().retain_batch(bank_id=ctx.bank_id, items=tagged_items)
            if not response.success:
                raise RuntimeError("Write was not accepted")
            count = int(getattr(response, "items_count", len(items)))
        except Exception as exc:
            logger.warning(
                "Hindsight retain_batch failed for brand=%s kind=%s: %s: %s",
                ctx.brand_id,
                kind,
                type(exc).__name__,
                _safe_error_summary(exc),
            )
            self._event(ctx, "retain", "Memory batch retain failed", count=len(items), ok=False, detail={"kind": kind})
            raise MemoryUnavailable() from None
        self._event(ctx, "retain", "Memory batch retained", count=count, detail={"kind": kind})
        return count

    def recall(
        self, ctx: BrandContext, query: str, *, max_items: int = 8, budget: str = "mid"
    ) -> list[MemoryItem]:
        self._require_context(ctx)
        max_items = max(0, min(int(max_items), 8))
        active_tag = f"brand:{ctx.brand_id}"
        response = None
        last_exc: Exception | None = None
        ensured_bank = False
        for attempt in range(2):
            try:
                response = self._get_client().recall(
                    bank_id=ctx.bank_id,
                    query=query,
                    max_tokens=4096,
                    budget=budget,
                    tags=[active_tag],
                    tags_match="all_strict",
                )
                break
            except Exception as exc:
                last_exc = exc
                if getattr(exc, "status", None) == 404 and not ensured_bank:
                    ensured_bank = True
                    self.ensure_bank(ctx)
                    continue
                if attempt == 0:
                    time.sleep(0.1)
        if response is None:
            if last_exc is not None:
                logger.warning(
                    "Hindsight recall failed for brand=%s: %s: %s",
                    ctx.brand_id,
                    type(last_exc).__name__,
                    _safe_error_summary(last_exc),
                )
            self._event(ctx, "recall", "Memory recall failed", ok=False)
            raise MemoryUnavailable() from None

        kept: list[MemoryItem] = []
        dropped = 0
        for result in response.results:
            tags = list(getattr(result, "tags", None) or [])
            if active_tag not in tags:
                dropped += 1
                self._event(
                    ctx, "security", "Dropped a memory with a mismatched brand tag", ok=False,
                    detail={"reason": "post-recall tag check"},
                )
                continue
            if len(kept) >= max_items:
                continue
            scores = getattr(result, "scores", None)
            score = getattr(scores, "overall", None) if scores is not None else None
            if not isinstance(score, (int, float)):
                score = None
            kept.append(MemoryItem(
                id=str(result.id), text=str(result.text)[:1000], type=getattr(result, "type", None),
                tags=tags, document_id=getattr(result, "document_id", None), score=score,
            ))
        self._event(ctx, "recall", "Brand memories recalled", count=len(kept), detail={"dropped": dropped})
        return kept

    def reflect(self, ctx: BrandContext, query: str, *, budget: str = "low") -> ReflectResult:
        self._require_context(ctx)
        response = None
        last_exc: Exception | None = None
        ensured_bank = False
        for attempt in range(2):
            try:
                response = self._get_client().reflect(
                    bank_id=ctx.bank_id,
                    query=f"{_REFLECTION_QUALITY_GUIDANCE}{query}",
                    budget=budget,
                    tags=[f"brand:{ctx.brand_id}"],
                    tags_match="all_strict",
                    include_facts=True,
                )
                break
            except Exception as exc:
                last_exc = exc
                if getattr(exc, "status", None) == 404 and not ensured_bank:
                    ensured_bank = True
                    self.ensure_bank(ctx)
                    continue
                if attempt == 0:
                    time.sleep(0.1)
        if response is None:
            if last_exc is not None:
                logger.warning(
                    "Hindsight reflect failed for brand=%s: %s: %s",
                    ctx.brand_id,
                    type(last_exc).__name__,
                    _safe_error_summary(last_exc),
                )
            self._event(ctx, "reflect", "Memory reflection failed", ok=False)
            raise MemoryUnavailable() from None
        based_on = getattr(response, "based_on", None)
        based_on_count: int | None = None
        dropped_facts = 0
        if based_on is not None:
            active_tag = f"brand:{ctx.brand_id}"
            memories = getattr(based_on, "memories", None) or []
            based_on_count = 0
            for fact in memories:
                tags = getattr(fact, "tags", None) or []
                if active_tag not in tags:
                    dropped_facts += 1
                    continue
                based_on_count += 1
        if dropped_facts:
            # Keep both the server log and the activity record free of foreign text or IDs.
            logger.warning(
                "Hindsight reflect returned %s fact(s) without the active brand tag for brand=%s; facts excluded",
                dropped_facts,
                ctx.brand_id,
            )
            self._event(
                ctx,
                "security",
                "Dropped reflection facts without the active brand tag",
                count=dropped_facts,
                ok=False,
                detail={"reason": "post-reflect tag check"},
            )
        result = ReflectResult(text=str(response.text), based_on_count=based_on_count, ok=True)
        self._event(ctx, "reflect", "Brand reflection completed", count=based_on_count)
        return result

    def delete_bank(self, ctx: BrandContext) -> None:
        self._require_context(ctx)
        try:
            self._get_client().delete_bank(bank_id=ctx.bank_id)
        except Exception as exc:
            logger.warning(
                "Hindsight delete_bank failed for brand=%s: %s: %s",
                ctx.brand_id,
                type(exc).__name__,
                _safe_error_summary(exc),
            )
            self._event(ctx, "bank", "Bank cleanup failed", ok=False)
            raise MemoryUnavailable() from None
        self._event(ctx, "bank", "Brand memory bank deleted")

    def wait_until_recallable(self, ctx: BrandContext, query: str, timeout_s: float = 60) -> bool:
        """Poll until at least one memory is visible, because extraction is asynchronous."""
        self._require_context(ctx)
        deadline = time.monotonic() + max(0, timeout_s)
        while True:
            try:
                if self.recall(ctx, query, max_items=1):
                    return True
            except MemoryUnavailable:
                pass
            if time.monotonic() >= deadline:
                return False
            time.sleep(min(5, max(0, deadline - time.monotonic())))
