"""Turn validated content and calculated facts into short memory entries."""

from __future__ import annotations

from datetime import date

from cia.data.metrics import MetricSummary
from cia.data.schema import PostRecord


def _unknown(value: float | None, suffix: str = "") -> str:
    return "unknown" if value is None else f"{value:g}{suffix}"


def format_post_memory(post: PostRecord) -> str:
    """Format only a validated row; unknown metrics stay visibly unknown."""
    if not isinstance(post, PostRecord):
        raise TypeError("Only validated post rows can be formatted for memory.")
    published = post.published_date.isoformat() if isinstance(post.published_date, date) else "unknown"
    caption_excerpt = post.caption[:500]
    return (
        f"Validated synthetic or imported post {post.post_id}: published {published} on "
        f"{post.platform}; topic {post.topic or 'unknown'}; format {post.content_format}. "
        f"Caption excerpt: {caption_excerpt}. Metrics: impressions {_unknown(post.impressions)}, "
        f"likes {_unknown(post.likes)}, comments {_unknown(post.comments)}, "
        f"shares {_unknown(post.shares)}, saves {_unknown(post.saves)}, "
        f"clicks {_unknown(post.clicks)}."
    )


def format_metric_memory(summary: MetricSummary) -> str:
    """Retain a computed summary with the sample count and platform in its text."""
    if not isinstance(summary, MetricSummary):
        raise TypeError("Only calculated metric summaries can be formatted for memory.")
    return summary.text
