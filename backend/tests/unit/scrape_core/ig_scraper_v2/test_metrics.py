from __future__ import annotations

from typing import Any

import pytest
from kiizama_scrape_core.ig_scraper_v2.metrics import calculate_metrics_from_scrape


def _metrics(likes: list[int | None]) -> dict[str, Any]:
    return calculate_metrics_from_scrape(
        {
            "user": {"follower_count": 1000},
            "posts": [{"like_count": count, "comment_count": 10} for count in likes],
        }
    )


def test_metrics_exclude_posts_with_hidden_likes() -> None:
    metrics = _metrics([90] * 10 + [None, -1])

    post_metrics = metrics["post_metrics"]
    assert post_metrics["total_posts"] == 12
    assert post_metrics["total_likes"] == 900
    assert post_metrics["avg_likes"] == 90
    assert post_metrics["total_comments"] == 120
    assert post_metrics["avg_comments"] == 10
    assert post_metrics["avg_engagement_rate"] == pytest.approx(0.1)
    assert metrics["overall_post_engagement_rate"] == pytest.approx(1.0)


@pytest.mark.parametrize("hidden", [None, -1])
def test_metrics_are_not_negative_when_all_likes_are_hidden(
    hidden: int | None,
) -> None:
    metrics = _metrics([hidden] * 12)

    post_metrics = metrics["post_metrics"]
    assert post_metrics["total_likes"] == 0
    assert post_metrics["avg_likes"] == 0
    assert post_metrics["avg_engagement_rate"] == 0
    assert metrics["overall_post_engagement_rate"] == 0
    assert post_metrics["total_comments"] == 120


def test_metrics_count_posts_with_zero_likes() -> None:
    metrics = _metrics([0, 100])

    assert metrics["post_metrics"]["avg_likes"] == 50
    assert metrics["post_metrics"]["avg_engagement_rate"] == pytest.approx(0.06)
