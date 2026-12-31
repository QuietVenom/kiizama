from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class TikTokProfile(BaseModel):
    """Profile totals are required: a missing total must never become a zero."""

    model_config = ConfigDict(coerce_numbers_to_str=True)

    id: str = Field(min_length=1)
    username: str = Field(min_length=1)
    full_name: str | None = None
    biography: str | None = None
    external_url: str | None = None
    profile_pic_url: str | None = None
    is_private: bool = False
    is_verified: bool = False
    follower_count: int
    following_count: int
    like_count: int
    video_count: int


class TikTokVideo(BaseModel):
    model_config = ConfigDict(coerce_numbers_to_str=True)

    id: str = Field(min_length=1)
    url: str
    caption: str | None = None
    published_at: datetime
    duration_seconds: int | None = None
    hashtags: list[str] = Field(default_factory=list)
    mentions: list[str] = Field(default_factory=list)
    is_ad: bool = False
    view_count: int
    like_count: int
    comment_count: int
    share_count: int
    save_count: int


class TikTokMetrics(BaseModel):
    """Totals and averages of the retrieved videos, not of the whole account."""

    total_videos: int = 0
    total_views: int = 0
    total_likes: int = 0
    total_comments: int = 0
    total_shares: int = 0
    total_saves: int = 0
    avg_views: float = 0.0
    avg_likes: float = 0.0
    avg_comments: float = 0.0
    avg_shares: float = 0.0
    avg_saves: float = 0.0
    # Empty, instead of zero, when there are no views to measure against.
    engagement_rate: float | None = None
    save_rate: float | None = None


class TikTokProfileResult(BaseModel):
    success: bool = False
    error: str | None = None
    profile: TikTokProfile | None = None
    videos: list[TikTokVideo] = Field(default_factory=list)
    metrics: TikTokMetrics = Field(default_factory=TikTokMetrics)
    ai_categories: list[str] = Field(default_factory=list)
    ai_roles: list[str] = Field(default_factory=list)
    ai_error: str | None = None


class TikTokScrapeResponse(BaseModel):
    results: dict[str, TikTokProfileResult] = Field(default_factory=dict)
    # Only set when no username could be resolved.
    error: str | None = None


__all__ = [
    "TikTokMetrics",
    "TikTokProfile",
    "TikTokProfileResult",
    "TikTokScrapeResponse",
    "TikTokVideo",
]
