from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import asdict, is_dataclass
from typing import Any

from pydantic import BaseModel


def _get_field_value(item: Any, key: str, default: Any = None) -> Any:
    if isinstance(item, dict):
        return item.get(key, default)
    return getattr(item, key, default)


def _coerce_dict(value: object) -> dict[str, Any]:
    if value is None or isinstance(value, type):
        return {}
    if isinstance(value, dict):
        return value
    if isinstance(value, Mapping):
        return dict(value)
    if is_dataclass(value) and not isinstance(value, type):
        return asdict(value)
    if isinstance(value, BaseModel):
        return value.model_dump()
    if isinstance(value, Mapping | Iterable):
        try:
            return dict(value)
        except (TypeError, ValueError):
            return {}
    return {}


def _coerce_list(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    if isinstance(value, tuple | set):
        return list(value)
    return []


def get_visible_like_count(post: Any) -> int | None:
    """Return the likes of a post, or None when the account hides them."""
    likes = _get_field_value(post, "like_count")
    return likes if isinstance(likes, int) and likes >= 0 else None


def calculate_metrics_from_scrape(scrape: Any) -> dict[str, Any]:
    """Calculate engagement metrics from scraped Instagram payloads."""
    scrape = scrape or {}
    user = _coerce_dict(_get_field_value(scrape, "user", {}))
    if not user:
        metrics = _get_field_value(scrape, "metrics", None)
        user = _coerce_dict(_get_field_value(metrics, "user", {}))

    posts = _coerce_list(_get_field_value(scrape, "posts", []))
    reels = _coerce_list(_get_field_value(scrape, "reels", []))
    recommended = _coerce_list(_get_field_value(scrape, "recommended_users", []))

    followers = user.get("follower_count", 0)
    followers = followers if isinstance(followers, int) else 0

    following = user.get("following_count", 0) if isinstance(user, dict) else 0
    following = following if isinstance(following, int) else 0

    media_count = user.get("media_count", 0) if isinstance(user, dict) else 0
    media_count = media_count if isinstance(media_count, int) else 0

    overall_post_engagement_rate = 0.0
    post_metrics = {
        "total_posts": len(posts),
        "total_likes": 0,
        "total_comments": 0,
        "avg_likes": 0.0,
        "avg_comments": 0.0,
        "avg_engagement_rate": 0.0,
        "hashtags_per_post": 0.0,
        "mentions_per_post": 0.0,
    }

    if posts:
        total_likes = 0
        total_comments = 0
        visible_likes_posts = 0
        visible_engagement = 0
        total_hashtags = 0
        total_mentions = 0

        for post in posts:
            likes = get_visible_like_count(post)
            comments = _get_field_value(post, "comment_count", 0) or 0
            if isinstance(comments, int):
                total_comments += comments
            # Without its likes, a post would understate the engagement rate.
            if likes is not None:
                visible_likes_posts += 1
                total_likes += likes
                visible_engagement += likes + comments

            hashtags = _coerce_list(_get_field_value(post, "usertags", []))
            if hashtags:
                total_hashtags += len(hashtags)

            mentions = _coerce_list(_get_field_value(post, "coauthor_producers", []))
            if mentions:
                total_mentions += len(mentions)

        count_posts = len(posts)
        post_metrics["total_likes"] = total_likes
        post_metrics["total_comments"] = total_comments
        post_metrics["avg_likes"] = (
            total_likes / visible_likes_posts if visible_likes_posts else 0.0
        )
        post_metrics["avg_comments"] = (
            total_comments / count_posts if count_posts else 0.0
        )
        if followers and visible_likes_posts:
            overall_post_engagement_rate = visible_engagement / followers
            post_metrics["avg_engagement_rate"] = (
                overall_post_engagement_rate / visible_likes_posts
            )
        post_metrics["hashtags_per_post"] = (
            total_hashtags / count_posts if count_posts else 0.0
        )
        post_metrics["mentions_per_post"] = (
            total_mentions / count_posts if count_posts else 0.0
        )

    reel_metrics = {
        "total_reels": len(reels),
        "total_plays": 0,
        "avg_plays": 0.0,
        "avg_reel_likes": 0.0,
        "avg_reel_comments": 0.0,
    }
    reel_total_likes = 0
    reel_total_comments = 0

    if reels:
        total_plays = 0

        for reel in reels:
            play_count = _get_field_value(reel, "play_count", 0)
            like_count = _get_field_value(reel, "like_count", 0)
            comment_count = _get_field_value(reel, "comment_count", 0)
            if isinstance(play_count, int):
                total_plays += play_count
            if isinstance(like_count, int):
                reel_total_likes += like_count
            if isinstance(comment_count, int):
                reel_total_comments += comment_count

        count_reels = len(reels)
        reel_metrics["total_plays"] = total_plays
        reel_metrics["avg_plays"] = total_plays / count_reels if count_reels else 0.0
        reel_metrics["avg_reel_likes"] = (
            reel_total_likes / count_reels if count_reels else 0.0
        )
        reel_metrics["avg_reel_comments"] = (
            reel_total_comments / count_reels if count_reels else 0.0
        )

    reel_total_engagement = reel_total_likes + reel_total_comments
    reel_engagement_rate_on_plays = (
        reel_total_engagement / reel_metrics["total_plays"]
        if reel_metrics["total_plays"]
        else 0.0
    )

    return {
        "user": user,
        "post_metrics": post_metrics,
        "reel_metrics": reel_metrics,
        "overall_post_engagement_rate": overall_post_engagement_rate,
        "reel_engagement_rate_on_plays": reel_engagement_rate_on_plays,
        "followers": followers,
        "following": following,
        "media_count": media_count,
        "is_verified": bool(user.get("is_verified"))
        if isinstance(user, dict)
        else False,
        "is_private": bool(user.get("is_private")) if isinstance(user, dict) else False,
        "recommended_users": recommended,
    }


__all__ = ["calculate_metrics_from_scrape", "get_visible_like_count"]
