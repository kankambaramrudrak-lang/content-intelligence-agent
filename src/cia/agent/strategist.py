"""Fixed, brand-scoped pipeline for evidence-aware content recommendations."""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass
from itertools import islice
from typing import Iterable

from cia.agent.llm import GroqChat, GroqUnavailable
from cia.agent.prompts import SYSTEM_PROMPT, build_user_prompt, redact_untrusted_text
from cia.brands import BrandContext
from cia.data.metrics import calculate_metrics, summarize_performance
from cia.data.sanitize import sanitize_caption
from cia.data.schema import MAX_ROWS, PostRecord
from cia.memory.store import MemoryItem, MemoryStore, MemoryUnavailable


_RECALL_QUERIES = (
    "brand audience voice tone profile guidelines do and do not",
    "brand topics covered content formats posts captions content gaps",
    "brand performance engagement metrics accepted rejected feedback patterns",
)
_MAX_RECALL_QUESTION_CHARS = 500
_MAX_RECALL_TOPICS = 5
_MAX_RECALL_TOPIC_CHARS = 60
_MAX_CONTEXT_RECALL_QUERY_CHARS = 1_000
_MAX_MEMORY_FACTS = 6
_CONTEXT_MEMORY_RESERVE = 3
_AREAS = frozenset(("topic", "format", "voice", "gap"))
_PERFORMANCE_CLAIM = re.compile(
    r"(?i)(?:\b\d+(?:[.,]\d+)?\s*(?:%|percent\b|x\b|times\b)|"
    r"\b(?:engagement(?:\s+rate)?|click[- ]?through(?:\s+rate)?|CTR|impressions|"
    r"likes|comments|shares|saves|clicks)\b.{0,24}\b\d+(?:[.,]\d+)?|"
    r"\b\d+(?:[.,]\d+)?\s+(?:impressions|likes|comments|shares|saves|clicks)\b)"
)


class StrategistError(RuntimeError):
    """A safe message for strategist failures that should be shown to a user."""


class StrategistInputError(ValueError):
    """The selected context or supplied historical rows are invalid."""


class StrategistResponseError(StrategistError):
    """Groq returned output that did not satisfy the checked response contract."""


@dataclass(frozen=True)
class EvidenceFact:
    id: str
    source: str
    statement: str
    source_id: str | None = None


@dataclass(frozen=True)
class Recommendation:
    area: str
    suggestion: str
    evidence: tuple[EvidenceFact, ...]
    assumptions: tuple[str, ...]


@dataclass(frozen=True)
class StrategistResult:
    recommendations: tuple[Recommendation, ...]
    evidence: tuple[EvidenceFact, ...]
    memory_status: str
    history_status: str
    limitations: tuple[str, ...]


class Strategist:
    """Use only the supplied BrandContext for memory and validated post scope."""

    def __init__(self, memory: MemoryStore, llm: GroqChat) -> None:
        self._memory = memory
        self._llm = llm

    def recommend(
        self,
        ctx: BrandContext,
        posts: Iterable[PostRecord],
        request: str,
    ) -> StrategistResult:
        if not isinstance(ctx, BrandContext):
            raise StrategistInputError("Select a brand through the server-side registry first.")
        if not isinstance(request, str) or not request.strip():
            raise StrategistInputError("Enter a short strategy question.")

        try:
            rows = list(islice(iter(posts), MAX_ROWS + 1))
        except TypeError:
            raise StrategistInputError("Strategy input must be an iterable of validated posts.") from None
        if len(rows) > MAX_ROWS:
            raise StrategistInputError(f"Strategy input cannot exceed {MAX_ROWS} validated posts.")
        for row in rows:
            if not isinstance(row, PostRecord):
                raise StrategistInputError("Strategy input must contain validated post records.")
            if row.brand_id != ctx.brand_id:
                raise StrategistInputError("A post does not belong to the selected brand workspace.")

        evidence, history_status = _history_evidence(rows)
        memories, memory_status = self._recall(ctx, request=request, posts=rows)
        evidence.extend(memories)
        limitations = _limitations(rows, evidence, memory_status, history_status)
        if len(request) > 1_200:
            limitations.append("The strategy question was shortened to keep the prompt bounded.")

        try:
            prompt = build_user_prompt(
                brand_slug=ctx.brand_slug,
                request=request,
                evidence=evidence,
                memory_status=memory_status,
                history_status=history_status,
            )
            response = self._llm.generate_json(SYSTEM_PROMPT, prompt)
        except GroqUnavailable as exc:
            raise StrategistError(str(exc)) from None
        except ValueError:
            raise StrategistError("The strategy context could not be prepared.") from None

        recommendations = _parse_response(response, evidence)
        return StrategistResult(
            recommendations=tuple(recommendations),
            evidence=tuple(evidence),
            memory_status=memory_status,
            history_status=history_status,
            limitations=tuple(dict.fromkeys(limitations)),
        )

    def _recall(
        self,
        ctx: BrandContext,
        *,
        request: str,
        posts: list[PostRecord],
    ) -> tuple[list[EvidenceFact], str]:
        active_tag = f"brand:{ctx.brand_id}"
        generic_seen: set[str] = set()
        context_seen: set[str] = set()
        generic_candidates: list[tuple[str, str]] = []
        context_candidates: list[tuple[str, str]] = []
        failures = 0
        context_query = _context_recall_query(request, posts)
        queries = (*_RECALL_QUERIES, context_query)
        for query_index, query in enumerate(queries):
            try:
                items = self._memory.recall(ctx, query, max_items=8, budget="low")
            except MemoryUnavailable:
                failures += 1
                continue
            for item in items:
                # MemoryStore already checks tags; this second check prevents an
                # incorrectly scoped adapter or test double from reaching Groq.
                if not isinstance(item, MemoryItem) or not item.tags or active_tag not in item.tags:
                    continue
                source_id = item.id
                is_context_result = query_index == len(queries) - 1
                bucket_seen = context_seen if is_context_result else generic_seen
                if source_id in bucket_seen or not item.text:
                    continue
                statement = redact_untrusted_text(item.text, max_chars=400)
                if not statement:
                    continue
                bucket_seen.add(source_id)
                candidate = (source_id, statement)
                if is_context_result:
                    context_candidates.append(candidate)
                else:
                    generic_candidates.append(candidate)

        # Keep a few slots for the question-specific search so generic results
        # cannot crowd out memories that directly match the user's request.
        context_first = context_candidates[:_CONTEXT_MEMORY_RESERVE]
        generic_slots = _MAX_MEMORY_FACTS - len(context_first)
        selected = list(context_first)
        selected_ids = {source_id for source_id, _statement in selected}
        for candidate in generic_candidates:
            if len(selected) - len(context_first) >= generic_slots:
                break
            if candidate[0] not in selected_ids:
                selected.append(candidate)
                selected_ids.add(candidate[0])
        if len(selected) < _MAX_MEMORY_FACTS:
            for candidate in context_candidates[len(context_first):]:
                if candidate[0] not in selected_ids:
                    selected.append(candidate)
                    selected_ids.add(candidate[0])
                if len(selected) == _MAX_MEMORY_FACTS:
                    break
        facts = [
            EvidenceFact(
                id=f"H{index:02d}",
                source="hindsight memory",
                statement=statement,
                source_id=source_id,
            )
            for index, (source_id, statement) in enumerate(selected, start=1)
        ]

        if failures == len(queries):
            status = "unavailable"
        elif failures:
            status = "partial"
        elif facts:
            status = "available"
        else:
            status = "empty"
        return facts, status


def _context_recall_query(request: str, posts: list[PostRecord]) -> str:
    """Add only a bounded question and sanitized topic labels to one retrieval query."""
    question = redact_untrusted_text(request, max_chars=_MAX_RECALL_QUESTION_CHARS).strip()
    topic_labels: dict[str, str] = {}
    topic_counts: Counter[str] = Counter()
    for post in posts:
        if not isinstance(post.topic, str) or not post.topic.strip():
            continue
        label = redact_untrusted_text(post.topic.strip(), max_chars=_MAX_RECALL_TOPIC_CHARS).strip()
        if not label:
            continue
        key = label.casefold()
        topic_labels.setdefault(key, label)
        topic_counts[key] += 1

    selected_topics = [
        topic_labels[key] for key, _count in topic_counts.most_common(_MAX_RECALL_TOPICS)
    ]
    topics = ", ".join(selected_topics) if selected_topics else "(none supplied)"
    query = f"Current strategy question: {question}\nValidated dataset topics: {topics}"
    return query[:_MAX_CONTEXT_RECALL_QUERY_CHARS]


def _safe_label(value: str, *, max_chars: int = 80) -> str:
    cleaned = redact_untrusted_text(value, max_chars=max_chars)
    return cleaned or "unspecified"


def _history_evidence(posts: list[PostRecord]) -> tuple[list[EvidenceFact], str]:
    facts: list[EvidenceFact] = []
    if not posts:
        facts.append(EvidenceFact(
            id="D01", source="validated history", statement="No validated historical posts were supplied."
        ))
        return facts, "empty"

    facts.append(EvidenceFact(
        id="D01",
        source="validated history",
        statement=f"The selected brand supplied {len(posts)} validated historical posts.",
    ))
    frame = calculate_metrics(posts)
    known_rates = sum(value is not None for value in frame["engagement_rate"])
    facts.append(EvidenceFact(
        id="D02",
        source="validated history",
        statement=(
            f"Engagement rates are known for {known_rates} of {len(posts)} posts; "
            f"the other {len(posts) - known_rates} rates remain unknown."
        ),
    ))

    summaries = summarize_performance(posts)
    if summaries:
        ordered = sorted(summaries, key=lambda item: item.normalized_to_platform_median)
        selected = ordered if len(ordered) <= 8 else ordered[:4] + ordered[-4:]
        for summary in selected:
            fmt = _safe_label(summary.content_format)
            platform = _safe_label(summary.platform, max_chars=20)
            facts.append(EvidenceFact(
                id=f"D{len(facts) + 1:02d}",
                source="calculated metrics",
                statement=(
                    f"For {platform} {fmt}, the calculated median engagement rate was "
                    f"{summary.median_engagement_rate:.2%} across {summary.post_count} posts; "
                    f"the calculated {platform} brand median was "
                    f"{summary.platform_median_engagement_rate:.2%} "
                    f"({summary.normalized_to_platform_median:.2f} times that median)."
                ),
            ))
    else:
        facts.append(EvidenceFact(
            id=f"D{len(facts) + 1:02d}",
            source="calculated metrics",
            statement=(
                "No comparative performance summary is available. A comparison needs at least "
                "five known rates in the same brand and platform group and a non-zero baseline."
            ),
        ))

    topic_counts = Counter(
        _safe_label(post.topic, max_chars=80)
        for post in posts
        if isinstance(post.topic, str) and post.topic.strip()
    )
    for topic, count in topic_counts.most_common(5):
        facts.append(EvidenceFact(
            id=f"D{len(facts) + 1:02d}",
            source="validated history",
            statement=f"The topic {topic!r} appears in {count} validated posts.",
        ))

    format_counts = Counter(
        (post.platform, _safe_label(post.content_format, max_chars=80))
        for post in posts
    )
    for (platform, content_format), count in format_counts.most_common(3):
        facts.append(EvidenceFact(
            id=f"D{len(facts) + 1:02d}",
            source="validated history",
            statement=(
                f"The format {content_format!r} appears in {count} validated "
                f"{_safe_label(platform, max_chars=20)} posts."
            ),
        ))
    return facts, "available"


def _limitations(
    posts: list[PostRecord],
    evidence: list[EvidenceFact],
    memory_status: str,
    history_status: str,
) -> list[str]:
    limitations: list[str] = []
    if history_status == "empty":
        limitations.append("No validated post history was supplied; history-based conclusions are unavailable.")
    elif not any(fact.source == "calculated metrics" and "median engagement rate was" in fact.statement for fact in evidence):
        limitations.append("No comparative performance metrics met the minimum sample and baseline requirements.")
    frame = calculate_metrics(posts)
    missing = sum(value is None for value in frame["engagement_rate"])
    if posts and missing:
        limitations.append(f"Performance rates are unknown for {missing} of {len(posts)} supplied posts.")
    if memory_status in {"unavailable", "partial"}:
        limitations.append("Some Hindsight memories were unavailable; recommendations use only the evidence shown.")
    elif memory_status == "empty":
        limitations.append("No relevant Hindsight memories were found for this brand.")
    return limitations


def _parse_response(raw: str, evidence: list[EvidenceFact]) -> list[Recommendation]:
    try:
        payload = json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        raise StrategistResponseError("The strategist returned malformed JSON.") from None
    if not isinstance(payload, dict) or set(payload) != {"recommendations"}:
        raise StrategistResponseError("The strategist response did not match the expected format.")
    rows = payload["recommendations"]
    if not isinstance(rows, list) or len(rows) != len(_AREAS):
        raise StrategistResponseError("The strategist response did not include all recommendation areas.")

    by_id = {item.id: item for item in evidence}
    recommendations: list[Recommendation] = []
    seen_areas: set[str] = set()
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"area", "suggestion", "evidence_ids", "assumptions"}:
            raise StrategistResponseError("A strategist recommendation was malformed.")
        area = row["area"]
        suggestion = row["suggestion"]
        evidence_ids = row["evidence_ids"]
        assumptions = row["assumptions"]
        if not isinstance(area, str) or area not in _AREAS or area in seen_areas:
            raise StrategistResponseError("The strategist returned a duplicate or unknown recommendation area.")
        if not isinstance(suggestion, str) or not suggestion.strip() or len(suggestion) > 400:
            raise StrategistResponseError("A strategist recommendation had invalid text.")
        if not isinstance(evidence_ids, list) or len(evidence_ids) > 4 or any(not isinstance(i, str) for i in evidence_ids):
            raise StrategistResponseError("A strategist recommendation had invalid evidence references.")
        if not isinstance(assumptions, list) or not 1 <= len(assumptions) <= 3:
            raise StrategistResponseError("Every recommendation must include one to three assumptions.")

        cited: list[EvidenceFact] = []
        for evidence_id in dict.fromkeys(evidence_ids):
            fact = by_id.get(evidence_id)
            if fact is None:
                raise StrategistResponseError("The strategist referenced evidence that was not supplied.")
            cited.append(fact)

        safe_suggestion = redact_untrusted_text(suggestion, max_chars=400)
        safe_assumptions = tuple(
            redact_untrusted_text(item, max_chars=300)
            if isinstance(item, str) else ""
            for item in assumptions
        )
        if not safe_suggestion or any(not item for item in safe_assumptions):
            raise StrategistResponseError("A strategist recommendation contained invalid text.")
        if any(_PERFORMANCE_CLAIM.search(text) for text in (safe_suggestion, *safe_assumptions)):
            raise StrategistResponseError("The strategist included an unsupported performance metric.")
        if not cited:
            safe_assumptions = (
                "This is a general hypothesis without direct supporting evidence; test it before treating it as a brand fact.",
                *safe_assumptions,
            )
            safe_assumptions = safe_assumptions[:3]

        recommendations.append(Recommendation(
            area=area,
            suggestion=safe_suggestion,
            evidence=tuple(cited),
            assumptions=safe_assumptions,
        ))
        seen_areas.add(area)

    if seen_areas != _AREAS:
        raise StrategistResponseError("The strategist response did not cover every recommendation area.")
    return recommendations
