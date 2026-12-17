"""Server-side UI service functions that coordinate Registry, Data, Memory, and Strategist."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from cia.agent.llm import GroqChat
from cia.agent.strategist import Strategist, StrategistResult
from cia.brands import BrandContext, Registry
from cia.config import Settings
from cia.data.metrics import calculate_metrics, summarize_performance
from cia.data.schema import OPTIONAL_COLUMNS, PostRecord, REQUIRED_COLUMNS, ValidationResult
from cia.data.validate import validate_csv
from cia.memory.activity import ActivityLog
from cia.memory.formatters import format_metric_memory, format_post_memory
from cia.memory.store import MemoryStore, ReflectResult


DEFAULT_DEMO_DIR = Path(__file__).resolve().parents[3] / "demo_data"
DEFAULT_REFLECTION_QUERY = (
    "What content patterns separate high and low performers, which topics are "
    "overused, and what content gaps exist for this brand?"
)


@dataclass(frozen=True)
class DashboardSummary:
    post_count: int
    known_rate_count: int
    platforms: tuple[str, ...]
    top_format_label: str
    top_format_ratio: float | None


def _tag_part(value: str | None) -> str:
    if not value:
        return ""
    return "".join(char.lower() if char.isalnum() else "-" for char in value).strip("-")[:64]


def resolve_brand_context(
    registry: Registry, agency_id: str | None, brand_slug: str | None
) -> BrandContext:
    """Re-resolve BrandContext server-side; never trust client-stored context objects."""
    if not agency_id or not brand_slug:
        raise PermissionError("Sign in and select an authorized brand first.")
    return registry.resolve(agency_id, brand_slug)


def has_bundled_demo(brand_slug: str, *, data_dir: Path = DEFAULT_DEMO_DIR) -> bool:
    return (data_dir / f"{brand_slug}.csv").is_file()


def build_csv_template() -> str:
    """Return a schema-valid CSV template built from REQUIRED_COLUMNS and OPTIONAL_COLUMNS."""
    columns = (*REQUIRED_COLUMNS, *OPTIONAL_COLUMNS)
    header = ",".join(columns)
    sample_values = {
        "post_id": "client-post-001",
        "platform": "linkedin",
        "published_date": "2026-03-01",
        "caption": "Customer onboarding lesson: concise checklist for teams.",
        "content_format": "carousel",
        "topic": "onboarding",
        "impressions": "1500",
        "likes": "60",
        "comments": "12",
        "shares": "8",
        "saves": "10",
        "clicks": "45",
        "engagement_rate": "",
    }
    row = ",".join(sample_values[col] for col in columns)
    return f"{header}\n{row}\n"


def load_bundled_demo(
    registry: Registry,
    agency_id: str,
    brand_slug: str,
    *,
    data_dir: Path = DEFAULT_DEMO_DIR,
) -> ValidationResult:
    """Load and validate the bundled CSV for the authorized brand if one exists."""
    ctx = resolve_brand_context(registry, agency_id, brand_slug)
    path = data_dir / f"{ctx.brand_slug}.csv"
    if not path.is_file():
        raise FileNotFoundError(
            f"No bundled demo CSV exists for '{ctx.brand_slug}'. Upload a CSV in Tab 3."
        )
    return validate_csv(path.read_bytes(), path.name, expected_brand_id=ctx.brand_id)


def validate_uploaded_csv(
    registry: Registry,
    agency_id: str,
    brand_slug: str,
    data: bytes | str,
    filename: str,
) -> ValidationResult:
    """Validate uploaded CSV bytes against the server-resolved BrandContext."""
    ctx = resolve_brand_context(registry, agency_id, brand_slug)
    return validate_csv(data, filename, expected_brand_id=ctx.brand_id)


def build_dashboard_summary(posts: tuple[PostRecord, ...] | list[PostRecord]) -> DashboardSummary:
    """Compute top-level KPI metrics from validated PostRecord rows."""
    if not posts:
        return DashboardSummary(
            post_count=0,
            known_rate_count=0,
            platforms=(),
            top_format_label="No posts loaded",
            top_format_ratio=None,
        )
    frame = calculate_metrics(posts)
    known_rates = sum(value is not None for value in frame["engagement_rate"])
    platforms = tuple(sorted({post.platform for post in posts}))
    summaries = summarize_performance(posts)
    if summaries:
        best = max(summaries, key=lambda item: item.normalized_to_platform_median)
        top_label = f"{best.platform.title()} · {best.content_format}"
        top_ratio = best.normalized_to_platform_median
    else:
        top_label = "Needs >= 5 rated posts"
        top_ratio = None
    return DashboardSummary(
        post_count=len(posts),
        known_rate_count=known_rates,
        platforms=platforms,
        top_format_label=top_label,
        top_format_ratio=top_ratio,
    )


def retain_validated_posts(
    registry: Registry,
    agency_id: str,
    brand_slug: str,
    posts: tuple[PostRecord, ...] | list[PostRecord],
    *,
    settings: Settings | None = None,
    activity: ActivityLog | None = None,
    store_factory: Callable[..., MemoryStore] | None = None,
) -> tuple[int, int]:
    """Ensure the brand bank exists and retain validated posts + metric summaries."""
    ctx = resolve_brand_context(registry, agency_id, brand_slug)
    if not posts:
        return 0, 0

    for post in posts:
        if post.brand_id != ctx.brand_id:
            raise PermissionError("Refusing to retain posts that do not match the active brand.")

    summaries = summarize_performance(posts)
    post_items: list[dict[str, Any]] = []
    for post in posts:
        tags = [f"platform:{post.platform}"]
        fmt_tag = _tag_part(post.content_format)
        if fmt_tag:
            tags.append(f"format:{fmt_tag}")
        topic_tag = _tag_part(post.topic)
        if topic_tag:
            tags.append(f"topic:{topic_tag}")
        post_items.append({
            "content": format_post_memory(post),
            "timestamp": post.published_date.isoformat(),
            "context": "Validated brand content post.",
            "document_id": f"cia-{ctx.brand_slug}-{post.post_id}",
            "metadata": {
                "post_id": post.post_id,
                "platform": post.platform,
                "content_format": post.content_format,
            },
            "tags": tags,
        })

    summary_items = [
        {
            "content": format_metric_memory(summary),
            "context": "Calculated from validated brand posts.",
            "document_id": (
                f"cia-{ctx.brand_slug}-summary-{summary.platform}-{_tag_part(summary.content_format)}"
            ),
            "metadata": {
                "platform": summary.platform,
                "content_format": summary.content_format,
                "post_count": str(summary.post_count),
            },
            "tags": [
                f"platform:{summary.platform}",
                f"format:{_tag_part(summary.content_format)}",
            ],
        }
        for summary in summaries
    ]

    make_store = store_factory or MemoryStore
    with make_store(activity=activity, settings=settings) as store:
        store.ensure_bank(
            ctx,
            mission="Remember this brand's validated content history and performance summaries.",
        )
        retained_posts = store.retain_batch(ctx, post_items, kind="post")
        retained_summaries = (
            store.retain_batch(ctx, summary_items, kind="metric-summary")
            if summary_items
            else 0
        )
    return retained_posts, retained_summaries


def run_strategy_request(
    registry: Registry,
    agency_id: str,
    brand_slug: str,
    posts: tuple[PostRecord, ...] | list[PostRecord],
    request: str,
    *,
    settings: Settings,
    activity: ActivityLog | None = None,
    store_factory: Callable[..., MemoryStore] | None = None,
    llm_factory: Callable[..., GroqChat] | None = None,
) -> StrategistResult:
    """Resolve BrandContext server-side and execute the Strategist pipeline."""
    ctx = resolve_brand_context(registry, agency_id, brand_slug)
    make_store = store_factory or MemoryStore
    make_llm = llm_factory or GroqChat
    with make_store(activity=activity, settings=settings) as store:
        with make_llm(settings=settings) as llm:
            strategist = Strategist(memory=store, llm=llm)
            return strategist.recommend(ctx, posts, request)


def run_brand_reflection(
    registry: Registry,
    agency_id: str,
    brand_slug: str,
    *,
    query: str = DEFAULT_REFLECTION_QUERY,
    settings: Settings | None = None,
    activity: ActivityLog | None = None,
    store_factory: Callable[..., MemoryStore] | None = None,
) -> ReflectResult:
    """Resolve BrandContext server-side and run a Hindsight reflection."""
    ctx = resolve_brand_context(registry, agency_id, brand_slug)
    make_store = store_factory or MemoryStore
    with make_store(activity=activity, settings=settings) as store:
        return store.reflect(ctx, query, budget="low")
