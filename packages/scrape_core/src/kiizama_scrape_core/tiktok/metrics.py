from __future__ import annotations

from collections.abc import Sequence

from .schemas import TikTokMetrics, TikTokVideo


def calculate_tiktok_metrics(videos: Sequence[TikTokVideo]) -> TikTokMetrics:
    """Summarize the retrieved videos, measuring interactions against views."""
    if not videos:
        return TikTokMetrics()

    count = len(videos)
    views = sum(video.view_count for video in videos)
    likes = sum(video.like_count for video in videos)
    comments = sum(video.comment_count for video in videos)
    shares = sum(video.share_count for video in videos)
    saves = sum(video.save_count for video in videos)

    return TikTokMetrics(
        total_videos=count,
        total_views=views,
        total_likes=likes,
        total_comments=comments,
        total_shares=shares,
        total_saves=saves,
        avg_views=views / count,
        avg_likes=likes / count,
        avg_comments=comments / count,
        avg_shares=shares / count,
        avg_saves=saves / count,
        engagement_rate=(likes + comments + shares) / views if views else None,
        save_rate=saves / views if views else None,
    )


__all__ = ["calculate_tiktok_metrics"]
