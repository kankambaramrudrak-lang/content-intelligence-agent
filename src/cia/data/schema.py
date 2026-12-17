"""Shared names and small data objects for validated content rows."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


MAX_CSV_BYTES = 5_000_000
MAX_ROWS = 5_000
MAX_CAPTION_LENGTH = 5_000
MIN_COMPARISON_SAMPLE = 5

REQUIRED_COLUMNS = (
    "post_id",
    "platform",
    "published_date",
    "caption",
    "content_format",
)
OPTIONAL_COLUMNS = (
    "topic",
    "impressions",
    "likes",
    "comments",
    "shares",
    "saves",
    "clicks",
    "engagement_rate",
)
SPECIAL_COLUMNS = ("brand_id",)
ALLOWED_COLUMNS = frozenset((*REQUIRED_COLUMNS, *OPTIONAL_COLUMNS, *SPECIAL_COLUMNS))
ALLOWED_PLATFORMS = frozenset(("linkedin", "instagram"))
COUNT_COLUMNS = ("impressions", "likes", "comments", "shares", "saves", "clicks")
NUMERIC_COLUMNS = (*COUNT_COLUMNS, "engagement_rate")


@dataclass(frozen=True)
class ValidationIssue:
    row: int | None
    column: str | None
    message: str


@dataclass(frozen=True)
class PostRecord:
    """One normalized row; brand_id is assigned by the server, never copied from CSV."""

    post_id: str
    platform: str
    published_date: date
    caption: str
    content_format: str
    topic: str | None = None
    impressions: float | None = None
    likes: float | None = None
    comments: float | None = None
    shares: float | None = None
    saves: float | None = None
    clicks: float | None = None
    engagement_rate: float | None = None
    brand_id: str | None = None
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class ValidationResult:
    rows: tuple[PostRecord, ...]
    errors: tuple[ValidationIssue, ...]
    warnings: tuple[ValidationIssue, ...]

    @property
    def ok(self) -> bool:
        return not self.errors
