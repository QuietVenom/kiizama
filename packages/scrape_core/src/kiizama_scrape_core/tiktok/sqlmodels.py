import uuid
from datetime import datetime
from typing import Any, cast

from sqlalchemy import BigInteger, Column, DateTime, Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from ..ig_scraper_v2.sqlmodels import PRIVATE_SCHEMA, generate_uuid7, utcnow


class TikTokProfileRecord(SQLModel, table=True):
    __tablename__ = cast(Any, "tiktok_profiles")
    __table_args__ = {"schema": PRIVATE_SCHEMA}

    id: uuid.UUID = Field(default_factory=generate_uuid7, primary_key=True)
    tiktok_id: str = Field(unique=True, index=True, max_length=64)
    username: str = Field(unique=True, index=True, max_length=255)
    full_name: str | None = Field(default=None, max_length=255)
    biography: str | None = None
    external_url: str | None = Field(default=None, max_length=2048)
    profile_pic_url: str | None = Field(default=None, max_length=2048)
    is_private: bool = False
    is_verified: bool = False
    follower_count: int = Field(sa_type=BigInteger)
    following_count: int = Field(sa_type=BigInteger)
    like_count: int = Field(sa_type=BigInteger)
    video_count: int = Field(sa_type=BigInteger)
    ai_categories: list[str] = Field(
        default_factory=list,
        sa_column=Column(JSONB, nullable=False),
    )
    ai_roles: list[str] = Field(
        default_factory=list,
        sa_column=Column(JSONB, nullable=False),
    )
    created_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    # The 24-hour expiration is measured from this date, so only saving a
    # successful retrieval may change it.
    updated_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class TikTokVideosDocument(SQLModel, table=True):
    __tablename__ = cast(Any, "tiktok_videos_documents")
    __table_args__ = (
        Index(
            "idx_tiktok_videos_documents_profile_updated_at",
            "profile_id",
            "updated_at",
        ),
        {"schema": PRIVATE_SCHEMA},
    )

    id: uuid.UUID = Field(default_factory=generate_uuid7, primary_key=True)
    profile_id: uuid.UUID = Field(foreign_key=f"{PRIVATE_SCHEMA}.tiktok_profiles.id")
    items: list[dict[str, Any]] = Field(
        default_factory=list,
        sa_column=Column(JSONB, nullable=False),
    )
    created_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    updated_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class TikTokMetricsRecord(SQLModel, table=True):
    __tablename__ = cast(Any, "tiktok_metrics")
    __table_args__ = {"schema": PRIVATE_SCHEMA}

    id: uuid.UUID = Field(default_factory=generate_uuid7, primary_key=True)
    total_videos: int = 0
    total_views: int = Field(default=0, sa_type=BigInteger)
    total_likes: int = Field(default=0, sa_type=BigInteger)
    total_comments: int = Field(default=0, sa_type=BigInteger)
    total_shares: int = Field(default=0, sa_type=BigInteger)
    total_saves: int = Field(default=0, sa_type=BigInteger)
    avg_views: float = 0.0
    avg_likes: float = 0.0
    avg_comments: float = 0.0
    avg_shares: float = 0.0
    avg_saves: float = 0.0
    engagement_rate: float | None = None
    save_rate: float | None = None
    created_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    updated_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class TikTokProfileSnapshot(SQLModel, table=True):
    __tablename__ = cast(Any, "tiktok_profile_snapshots")
    __table_args__ = (
        Index(
            "idx_tiktok_profile_snapshots_profile_scraped_at",
            "profile_id",
            "scraped_at",
        ),
        {"schema": PRIVATE_SCHEMA},
    )

    id: uuid.UUID = Field(default_factory=generate_uuid7, primary_key=True)
    profile_id: uuid.UUID = Field(foreign_key=f"{PRIVATE_SCHEMA}.tiktok_profiles.id")
    videos_document_id: uuid.UUID = Field(
        foreign_key=f"{PRIVATE_SCHEMA}.tiktok_videos_documents.id"
    )
    metrics_id: uuid.UUID = Field(foreign_key=f"{PRIVATE_SCHEMA}.tiktok_metrics.id")
    scraped_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    created_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    updated_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class TikTokScrapeJob(SQLModel, table=True):
    __tablename__ = cast(Any, "tiktok_scrape_jobs")
    __table_args__ = (
        Index("idx_tiktok_scrape_jobs_owner_created_at", "owner_user_id", "created_at"),
        Index("idx_tiktok_scrape_jobs_status_created_at", "status", "created_at"),
        Index("idx_tiktok_scrape_jobs_expires_at", "expires_at"),
        {"schema": PRIVATE_SCHEMA},
    )

    id: uuid.UUID = Field(default_factory=generate_uuid7, primary_key=True)
    owner_user_id: uuid.UUID = Field(foreign_key=f"{PRIVATE_SCHEMA}.user.id")
    execution_mode: str = Field(default="apify", max_length=16)
    status: str = Field(default="queued", max_length=16)
    attempts: int = 0
    worker_id: str | None = Field(default=None, max_length=255)
    leased_until: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )
    heartbeat_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )
    completed_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )
    failed_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )
    expires_at: datetime = Field(
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    payload: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSONB, nullable=False),
    )
    summary: dict[str, Any] | None = Field(
        default=None,
        sa_column=Column(JSONB, nullable=True),
    )
    references: dict[str, Any] | None = Field(
        default=None,
        sa_column=Column(JSONB, nullable=True),
    )
    error_code: str | None = Field(default=None, max_length=64)
    error_message: str | None = None
    notification_id: str | None = Field(default=None, max_length=255)
    created_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    updated_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


__all__ = [
    "TikTokMetricsRecord",
    "TikTokProfileRecord",
    "TikTokProfileSnapshot",
    "TikTokScrapeJob",
    "TikTokVideosDocument",
]
