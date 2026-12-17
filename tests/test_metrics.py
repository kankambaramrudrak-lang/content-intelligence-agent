from datetime import date
from dataclasses import replace
from pathlib import Path

import pytest

from cia.data.metrics import calculate_metrics, summarize_performance
from cia.data.schema import PostRecord
from cia.data.validate import validate_csv


def post(
    post_id,
    *,
    rate=None,
    impressions=1000,
    likes=40,
    comments=10,
    shares=5,
    saves=None,
    clicks=20,
    brand="growthcraft-saas",
    platform="instagram",
    fmt="reel",
):
    return PostRecord(
        post_id=post_id,
        platform=platform,
        published_date=date(2026, 1, 1),
        caption="Synthetic example",
        content_format=fmt,
        impressions=impressions,
        likes=likes,
        comments=comments,
        shares=shares,
        saves=saves,
        clicks=clicks,
        engagement_rate=rate,
        brand_id=brand,
    )


def interaction_post(post_id, interactions, *, brand="growthcraft-saas", platform="instagram", fmt="reel"):
    return post(
        post_id,
        rate=None,
        likes=interactions,
        comments=0,
        shares=0,
        saves=0,
        clicks=None,
        brand=brand,
        platform=platform,
        fmt=fmt,
    )


def test_missing_saves_stay_unknown_and_known_values_are_hand_calculated():
    frame = calculate_metrics([
        post("unknown-saves", likes=40, comments=10, shares=5, saves=None, clicks=25),
        post("known-saves", likes=40, comments=10, shares=5, saves=5, clicks=25),
    ])
    # (40 likes + 10 comments + 5 shares) / 1,000 impressions = 0.055.
    assert frame.loc[0, "engagement_rate"] == 0.055
    assert frame.loc[0, "engagement_rate_source"] == "computed"
    assert frame.loc[0, "saves"] is None
    assert frame.loc[0, "click_through_rate"] == 0.025
    # Including the known 5 saves gives (40 + 10 + 5 + 5) / 1,000 = 0.06.
    assert frame.loc[1, "engagement_rate"] == 0.06


def test_zero_and_missing_impressions_never_create_rates_or_divide_by_zero():
    zero = post("zero-impressions", impressions=0, rate=0.14, clicks=5)
    missing = post("missing-impressions", impressions=None, rate=0.14, clicks=5, saves=None)
    frame = calculate_metrics([zero, missing])
    assert all(value is None for value in frame["engagement_rate"])
    assert all(value is None for value in frame["engagement_rate_source"])
    assert all(value is None for value in frame["click_through_rate"])
    assert frame.loc[1, "saves"] is None


def test_positive_ctr_is_clicks_divided_by_impressions():
    frame = calculate_metrics([post("ctr", impressions=500, clicks=15)])
    assert frame.loc[0, "click_through_rate"] == 0.03


def test_supplied_rate_is_preserved_when_raw_inputs_are_incomplete():
    row = replace(
        post("supplied", rate=0.12),
        likes=None,
        comments=None,
        shares=None,
    )
    frame = calculate_metrics([row])
    assert frame.loc[0, "engagement_rate"] == 0.12
    assert frame.loc[0, "engagement_rate_source"] == "supplied"
    assert frame.loc[0, "click_through_rate"] == 0.02


def test_normalization_is_scoped_to_brand_and_platform_and_requires_five_posts():
    saas_instagram = [interaction_post(f"saas-ig-{n}", n * 10) for n in range(1, 6)]
    fitness_instagram = [
        interaction_post(f"fitness-ig-{n}", 200 + n * 10, brand="growthcraft-fitness")
        for n in range(1, 6)
    ]
    saas_linkedin = [
        interaction_post(f"saas-li-{n}", 100 + n * 10, platform="linkedin")
        for n in range(1, 6)
    ]
    frame = calculate_metrics(saas_instagram + fitness_instagram + saas_linkedin)
    # Hand-calculated platform medians: SaaS/IG=.03, Fitness/IG=.23, SaaS/LinkedIn=.13.
    assert frame.loc[0, "platform_median_engagement_rate"] == 0.03
    assert frame.loc[0, "normalized_performance"] == pytest.approx(1 / 3)
    assert frame.loc[5, "platform_median_engagement_rate"] == 0.23
    assert frame.loc[10, "platform_median_engagement_rate"] == 0.13


def test_comparative_summaries_require_five_known_rates_per_format():
    four = [interaction_post(f"four-{index}", interactions) for index, interactions in enumerate((10, 20, 30, 40))]
    assert summarize_performance(four) == []
    assert summarize_performance(four, minimum_sample_size=1) == []
    assert all(
        value is None
        for value in calculate_metrics(four, minimum_sample_size=1)["platform_median_engagement_rate"]
    )
    five = four + [interaction_post("five", 50)]
    summaries = summarize_performance(five)
    assert len(summaries) == 1
    assert summaries[0].post_count == 5
    # Five computed rates are 1%, 2%, 3%, 4%, 5%, whose median is 3%.
    assert summaries[0].median_engagement_rate == 0.03
    assert summaries[0].normalized_to_platform_median == 1.0


def test_zero_platform_median_does_not_create_infinite_or_false_comparison():
    zero_rate_posts = [interaction_post(f"zero-{index}", 0) for index in range(5)]
    frame = calculate_metrics(zero_rate_posts)
    assert all(value is None for value in frame["platform_median_engagement_rate"])
    assert all(value is None for value in frame["normalized_performance"])
    assert summarize_performance(zero_rate_posts) == []


def test_missing_brand_id_disables_comparisons_for_mixed_saas_and_fitness_csvs():
    root = Path(__file__).resolve().parents[1] / "demo_data"
    unscoped_posts = []
    for slug in ("saas", "fitness"):
        result = validate_csv((root / f"{slug}.csv").read_bytes(), f"{slug}.csv")
        assert result.ok
        assert all(row.brand_id is None for row in result.rows)
        unscoped_posts.extend(result.rows)

    frame = calculate_metrics(unscoped_posts)
    assert all(value is None for value in frame["platform_median_engagement_rate"])
    assert all(value is None for value in frame["normalized_performance"])
    assert set(frame["comparison_status"]) == {"unavailable: missing server-assigned brand ID"}
    assert summarize_performance(unscoped_posts) == []


def test_missing_brand_rows_do_not_dilute_a_valid_brands_baseline():
    scoped = [interaction_post(f"scoped-{n}", n * 10) for n in range(1, 6)]
    unscoped = [replace(interaction_post(f"unscoped-{n}", 900), brand_id=None) for n in range(1, 6)]
    frame = calculate_metrics(scoped + unscoped)
    assert all(frame.loc[n, "platform_median_engagement_rate"] == 0.03 for n in range(5))
    assert all(frame.loc[n, "comparison_status"] == "available" for n in range(5))
    assert all(frame.loc[n, "platform_median_engagement_rate"] is None for n in range(5, 10))
