"""Generate deterministic fictional CSVs with planted performance patterns."""

from __future__ import annotations

import argparse
import csv
import random
from datetime import date, timedelta
from pathlib import Path


FIELDS = (
    "post_id", "platform", "published_date", "caption", "content_format", "topic",
    "impressions", "likes", "comments", "shares", "saves", "clicks",
)

BRANDS = {
    "saas": {
        "winning": "customer-story-carousel",
        "overused_topic": "product-updates",
        "topics": {
            "customer-story-carousel": "customer-stories",
            "text-post": "implementation-lessons",
            "product-update-video": "release-notes",
        },
        "rates": {
            "customer-story-carousel": 0.078,
            "text-post": 0.028,
            "product-update-video": 0.046,
        },
        "audience": "software teams",
    },
    "fitness": {
        "winning": "transformation-reel",
        "overused_topic": "generic-workout-tips",
        "topics": {
            "transformation-reel": "member-progress",
            "generic-tip": "training-basics",
            "coach-q-and-a": "coach-advice",
        },
        "rates": {
            "transformation-reel": 0.086,
            "generic-tip": 0.026,
            "coach-q-and-a": 0.047,
        },
        "audience": "local gym members",
    },
    "fashion": {
        "winning": "behind-the-scenes-reel",
        "overused_topic": "new-arrivals",
        "topics": {
            "behind-the-scenes-reel": "studio-process",
            "product-shot": "product-details",
            "styling-carousel": "wardrobe-pairings",
        },
        "rates": {
            "behind-the-scenes-reel": 0.091,
            "product-shot": 0.029,
            "styling-carousel": 0.058,
        },
        "audience": "independent style shoppers",
    },
}


def generate_rows(brand_slug: str, *, seed: int = 3107) -> list[dict[str, str]]:
    """Return 30 synthetic rows per brand, balanced by platform and format."""
    if brand_slug not in BRANDS:
        raise ValueError("Unknown demo brand.")
    spec = BRANDS[brand_slug]
    rng = random.Random(f"{seed}:{brand_slug}")
    rows: list[dict[str, str]] = []
    start = date(2026, 1, 5)
    formats = tuple(spec["rates"])
    index = 0
    for platform in ("linkedin", "instagram"):
        for content_format in formats:
            for sample in range(5):
                index += 1
                impressions = rng.randint(900, 4_500)
                rate = max(0.005, spec["rates"][content_format] + rng.uniform(-0.004, 0.004))
                interactions = round(impressions * rate)
                likes = round(interactions * 0.66)
                comments = round(interactions * 0.20)
                shares = round(interactions * 0.08)
                saves = max(0, interactions - likes - comments - shares)
                clicks = round(impressions * rng.uniform(0.012, 0.04))
                topic = (
                    spec["overused_topic"]
                    if sample % 2 == 0
                    else spec["topics"][content_format]
                )
                post_id = f"{brand_slug}-{platform[:2]}-{content_format}-{sample + 1:02d}"
                caption = (
                    f"Synthetic demo example for {spec['audience']}: a {content_format.replace('-', ' ')} "
                    f"about {topic.replace('-', ' ')}. This fictional post is included for memory tests."
                )
                rows.append({
                    "post_id": post_id,
                    "platform": platform,
                    "published_date": (start + timedelta(days=index * 3)).isoformat(),
                    "caption": caption,
                    "content_format": content_format,
                    "topic": topic,
                    "impressions": str(impressions),
                    "likes": str(likes),
                    "comments": str(comments),
                    "shares": str(shares),
                    "saves": str(saves),
                    "clicks": str(clicks),
                })
    return rows


def write_demo_csvs(output_dir: str | Path, *, seed: int = 3107) -> list[Path]:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    paths = []
    for brand_slug in BRANDS:
        path = output / f"{brand_slug}.csv"
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=FIELDS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(generate_rows(brand_slug, seed=seed))
        paths.append(path)
    return paths


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--seed", type=int, default=3107)
    args = parser.parse_args()
    paths = write_demo_csvs(args.output_dir, seed=args.seed)
    for path in paths:
        print(f"Generated {path.name}: {len(generate_rows(path.stem, seed=args.seed))} synthetic rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
