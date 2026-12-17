"""Pandas calculations for engagement and platform-specific comparisons."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Iterable

import pandas as pd

from cia.data.schema import MIN_COMPARISON_SAMPLE, PostRecord


@dataclass(frozen=True)
class MetricSummary:
    brand_id: str
    platform: str
    content_format: str
    post_count: int
    median_engagement_rate: float
    platform_median_engagement_rate: float
    normalized_to_platform_median: float
    text: str


def _present(value: object) -> bool:
    return value is not None and not pd.isna(value)


def _has_server_brand_id(value: object) -> bool:
    """Do not form a shared comparison group for rows without assigned identity."""
    return isinstance(value, str) and bool(value.strip())


def _minimum_samples(value: int) -> int:
    """Keep the approved five-post floor even if a caller requests less."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError("Minimum sample size must be a positive integer.")
    return max(MIN_COMPARISON_SAMPLE, value)


def calculate_metrics(
    posts: Iterable[PostRecord], *, minimum_sample_size: int = MIN_COMPARISON_SAMPLE
) -> pd.DataFrame:
    """Return validated rows with rates and normalized comparisons.

    Missing cells stay ``None``. If saves are present, they are included; if they
    are unknown, they remain unknown and are not silently added as zero.
    """
    minimum_sample_size = _minimum_samples(minimum_sample_size)
    records = [asdict(post) for post in posts]
    frame = pd.DataFrame(records, dtype=object)
    if frame.empty:
        for column in (
            "engagement_rate", "engagement_rate_source", "click_through_rate",
            "platform_median_engagement_rate", "normalized_performance", "comparison_status",
        ):
            frame[column] = pd.Series(dtype=object)
        return frame

    computed_rates: list[float | None] = []
    rate_sources: list[str | None] = []
    click_rates: list[float | None] = []
    for row in frame.to_dict(orient="records"):
        impressions = row.get("impressions")
        required_interactions = [row.get("likes"), row.get("comments"), row.get("shares")]
        has_positive_denominator = _present(impressions) and float(impressions) > 0
        can_compute = has_positive_denominator and all(
            _present(value) for value in required_interactions
        )
        if can_compute:
            known_interactions = [float(value) for value in required_interactions]
            if _present(row.get("saves")):
                known_interactions.append(float(row["saves"]))
            rate = sum(known_interactions) / float(impressions)
            source = "computed"
        elif has_positive_denominator and _present(row.get("engagement_rate")):
            rate = float(row["engagement_rate"])
            source = "supplied"
        else:
            rate = None
            source = None
        computed_rates.append(rate)
        rate_sources.append(source)

        clicks = row.get("clicks")
        if _present(impressions) and float(impressions) > 0 and _present(clicks):
            click_rates.append(float(clicks) / float(impressions))
        else:
            click_rates.append(None)

    frame["engagement_rate"] = computed_rates
    frame["engagement_rate_source"] = rate_sources
    frame["click_through_rate"] = click_rates

    groups: dict[tuple[str, object], list[int]] = {}
    for index, row in frame.iterrows():
        brand_id = row.get("brand_id")
        if not _has_server_brand_id(brand_id):
            continue
        key = (brand_id, row.get("platform"))
        groups.setdefault(key, []).append(index)

    platform_medians: dict[tuple[str, object], float | None] = {}
    normalized: list[float | None] = [None] * len(frame)
    comparison_status = [
        "unavailable: missing server-assigned brand ID"
        if not _has_server_brand_id(row.get("brand_id"))
        else "unavailable: unknown engagement rate"
        if not _present(row.get("engagement_rate"))
        else f"unavailable: fewer than {minimum_sample_size} valid brand/platform rates"
        for _, row in frame.iterrows()
    ]
    for key, indexes in groups.items():
        values = [
            float(frame.at[index, "engagement_rate"])
            for index in indexes
            if _present(frame.at[index, "engagement_rate"])
        ]
        if len(values) < minimum_sample_size:
            platform_medians[key] = None
            continue
        median = float(pd.Series(values, dtype="float64").median())
        platform_medians[key] = median if median > 0 else None
        if median <= 0:
            for index in indexes:
                if _present(frame.at[index, "engagement_rate"]):
                    comparison_status[index] = "unavailable: zero platform median"
            continue
        for index in indexes:
            rate = frame.at[index, "engagement_rate"]
            if _present(rate):
                normalized[index] = float(rate) / median
                comparison_status[index] = "available"

    # Object dtype keeps unknown comparisons as None instead of pandas' NaN.
    frame["platform_median_engagement_rate"] = pd.Series([
        platform_medians.get((row.get("brand_id"), row.get("platform")))
        if _has_server_brand_id(row.get("brand_id")) else None
        for _, row in frame.iterrows()
    ], dtype=object)
    frame["normalized_performance"] = pd.Series(normalized, dtype=object)
    frame["comparison_status"] = pd.Series(comparison_status, dtype=object)
    return frame


def summarize_performance(
    posts: Iterable[PostRecord], *, minimum_sample_size: int = MIN_COMPARISON_SAMPLE
) -> list[MetricSummary]:
    """Describe format medians only when each format has enough known rates."""
    minimum_sample_size = _minimum_samples(minimum_sample_size)
    frame = calculate_metrics(posts, minimum_sample_size=minimum_sample_size)
    if frame.empty:
        return []

    grouped: dict[tuple[object, str, str], list[int]] = {}
    for index, row in frame.iterrows():
        brand_id = row.get("brand_id")
        if not _has_server_brand_id(brand_id):
            continue
        key = (brand_id, str(row.get("platform")), str(row.get("content_format")))
        grouped.setdefault(key, []).append(index)

    summaries: list[MetricSummary] = []
    for (brand_id, platform, content_format), indexes in grouped.items():
        values = [
            float(frame.at[index, "engagement_rate"])
            for index in indexes
            if _present(frame.at[index, "engagement_rate"])
        ]
        if len(values) < minimum_sample_size:
            continue
        platform_median = frame.at[indexes[0], "platform_median_engagement_rate"]
        if not _present(platform_median) or float(platform_median) <= 0:
            continue
        median = float(pd.Series(values, dtype="float64").median())
        normalized = median / float(platform_median)
        summaries.append(MetricSummary(
            brand_id=brand_id,
            platform=platform,
            content_format=content_format,
            post_count=len(values),
            median_engagement_rate=median,
            platform_median_engagement_rate=float(platform_median),
            normalized_to_platform_median=normalized,
            text=(
                f"{platform} {content_format} posts had a median engagement rate of "
                f"{median:.2%}, {normalized:.2f} times the brand's {platform} median, "
                f"across {len(values)} posts."
            ),
        ))
    return summaries
