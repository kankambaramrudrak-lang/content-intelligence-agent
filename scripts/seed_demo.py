"""Seed the three fictional brand workspaces with validated demo content."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
# Running this file directly does not automatically add the source package to Python's path.
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from cia.brands import Registry  # noqa: E402
from cia.config import ConfigError  # noqa: E402
from cia.data.metrics import summarize_performance  # noqa: E402
from cia.data.validate import validate_csv  # noqa: E402
from cia.memory.formatters import format_metric_memory, format_post_memory  # noqa: E402
from cia.memory.store import MemoryStore, MemoryUnavailable  # noqa: E402


DEMO_BRANDS = ("saas", "fitness", "fashion")


class SeedDataError(ValueError):
    """A bundled demo CSV failed validation; the message contains no row content."""


def _tag_part(value: str | None) -> str | None:
    if not value:
        return None
    return "".join(char.lower() if char.isalnum() else "-" for char in value).strip("-")[:64]


def _load_validated(data_dir: Path, registry: Registry):
    loaded = []
    for brand_slug in DEMO_BRANDS:
        ctx = registry.resolve("growthcraft", brand_slug)
        path = data_dir / f"{brand_slug}.csv"
        try:
            raw = path.read_bytes()
        except OSError:
            raise SeedDataError(f"Demo dataset for {brand_slug} could not be read.") from None
        result = validate_csv(
            raw,
            path.name,
            expected_brand_id=ctx.brand_id,
        )
        if not result.ok or result.warnings or not result.rows:
            raise SeedDataError(f"Demo dataset for {brand_slug} did not pass validation.")
        loaded.append((ctx, result.rows))
    return loaded


def seed_demo(
    *,
    registry: Registry,
    store: MemoryStore,
    data_dir: str | Path = ROOT / "demo_data",
) -> dict[str, dict[str, int]]:
    """Validate all bundled files first, then retain each brand through its context."""
    loaded = _load_validated(Path(data_dir), registry)
    report: dict[str, dict[str, int]] = {}
    for ctx, posts in loaded:
        summaries = summarize_performance(posts)
        post_items: list[dict[str, Any]] = []
        for post in posts:
            tags = [f"platform:{post.platform}", f"format:{_tag_part(post.content_format)}"]
            topic_tag = _tag_part(post.topic)
            if topic_tag:
                tags.append(f"topic:{topic_tag}")
            tags.append("source:synthetic")
            post_items.append({
                "content": format_post_memory(post),
                "timestamp": post.published_date.isoformat(),
                "context": "Validated synthetic demo post.",
                "document_id": f"h3-demo-{ctx.brand_slug}-{post.post_id}",
                "metadata": {
                    "post_id": post.post_id,
                    "platform": post.platform,
                    "content_format": post.content_format,
                },
                "tags": tags,
            })

        summary_items = []
        for summary in summaries:
            summary_items.append({
                "content": format_metric_memory(summary),
                "context": "Calculated from validated synthetic posts.",
                "document_id": (
                    f"h3-demo-{ctx.brand_slug}-summary-"
                    f"{summary.platform}-{_tag_part(summary.content_format)}"
                ),
                "metadata": {
                    "platform": summary.platform,
                    "content_format": summary.content_format,
                    "post_count": str(summary.post_count),
                },
                "tags": [
                    f"platform:{summary.platform}",
                    f"format:{_tag_part(summary.content_format)}",
                    "source:synthetic",
                ],
            })

        store.ensure_bank(ctx, mission="Remember this brand's validated synthetic content history and performance summaries.")
        retained_posts = store.retain_batch(ctx, post_items, kind="post")
        retained_summaries = store.retain_batch(ctx, summary_items, kind="metric-summary") if summary_items else 0
        report[ctx.brand_slug] = {
            "posts": retained_posts,
            "summaries": retained_summaries,
        }
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "demo_data")
    args = parser.parse_args()
    try:
        registry = Registry()
        with MemoryStore() as store:
            report = seed_demo(registry=registry, store=store, data_dir=args.data_dir)
    except (ConfigError, SeedDataError, MemoryUnavailable) as exc:
        print(str(exc))
        return 1
    for brand_slug, counts in report.items():
        print(f"Seeded {brand_slug}: {counts['posts']} posts and {counts['summaries']} summaries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
