"""add tiktok profile tables

Revision ID: 20261227_0001
Revises: 20260511_0001
Create Date: 2026-12-27 00:00:00.000000
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "20261227_0001"
down_revision = "20260511_0001"
branch_labels = None
depends_on = None

_UNSCHEDULE_JOB_CLEANUP = """
            PERFORM cron.unschedule(jobid)
            FROM cron.job
            WHERE jobname = 'cleanup-tiktok-scrape-jobs';
"""
_SCHEDULE_JOB_CLEANUP = """
            PERFORM cron.schedule(
              'cleanup-tiktok-scrape-jobs',
              '0 * * * *',
              $job$
              DELETE FROM private.tiktok_scrape_jobs
              WHERE expires_at < now();
              $job$
            );
"""


def _run_if_pg_cron_exists(statements: str) -> None:
    op.execute(
        f"""
        DO $$
        BEGIN
          IF EXISTS (
            SELECT 1
            FROM pg_extension
            WHERE extname = 'pg_cron'
          ) THEN
            {statements}
          END IF;
        END
        $$;
        """
    )


def _jsonb() -> postgresql.JSONB:
    return postgresql.JSONB(astext_type=sa.Text())


def _audit_columns() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "tiktok_profiles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tiktok_id", sa.String(length=64), nullable=False),
        sa.Column("username", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=255), nullable=True),
        sa.Column("biography", sa.String(), nullable=True),
        sa.Column("external_url", sa.String(length=2048), nullable=True),
        sa.Column("profile_pic_url", sa.String(length=2048), nullable=True),
        sa.Column("is_private", sa.Boolean(), nullable=False),
        sa.Column("is_verified", sa.Boolean(), nullable=False),
        sa.Column("follower_count", sa.BigInteger(), nullable=False),
        sa.Column("following_count", sa.BigInteger(), nullable=False),
        sa.Column("like_count", sa.BigInteger(), nullable=False),
        sa.Column("video_count", sa.BigInteger(), nullable=False),
        sa.Column("ai_categories", _jsonb(), nullable=False),
        sa.Column("ai_roles", _jsonb(), nullable=False),
        *_audit_columns(),
        sa.PrimaryKeyConstraint("id"),
        schema="private",
    )
    op.create_index(
        "ix_private_tiktok_profiles_tiktok_id",
        "tiktok_profiles",
        ["tiktok_id"],
        unique=True,
        schema="private",
    )
    op.create_index(
        "ix_private_tiktok_profiles_username",
        "tiktok_profiles",
        ["username"],
        unique=True,
        schema="private",
    )
    op.create_table(
        "tiktok_videos_documents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("profile_id", sa.Uuid(), nullable=False),
        sa.Column("items", _jsonb(), nullable=False),
        *_audit_columns(),
        sa.ForeignKeyConstraint(["profile_id"], ["private.tiktok_profiles.id"]),
        sa.PrimaryKeyConstraint("id"),
        schema="private",
    )
    op.create_index(
        "idx_tiktok_videos_documents_profile_updated_at",
        "tiktok_videos_documents",
        ["profile_id", "updated_at"],
        schema="private",
    )
    op.create_table(
        "tiktok_metrics",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("total_videos", sa.Integer(), nullable=False),
        sa.Column("total_views", sa.BigInteger(), nullable=False),
        sa.Column("total_likes", sa.BigInteger(), nullable=False),
        sa.Column("total_comments", sa.BigInteger(), nullable=False),
        sa.Column("total_shares", sa.BigInteger(), nullable=False),
        sa.Column("total_saves", sa.BigInteger(), nullable=False),
        sa.Column("avg_views", sa.Float(), nullable=False),
        sa.Column("avg_likes", sa.Float(), nullable=False),
        sa.Column("avg_comments", sa.Float(), nullable=False),
        sa.Column("avg_shares", sa.Float(), nullable=False),
        sa.Column("avg_saves", sa.Float(), nullable=False),
        sa.Column("engagement_rate", sa.Float(), nullable=True),
        sa.Column("save_rate", sa.Float(), nullable=True),
        *_audit_columns(),
        sa.PrimaryKeyConstraint("id"),
        schema="private",
    )
    op.create_table(
        "tiktok_profile_snapshots",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("profile_id", sa.Uuid(), nullable=False),
        sa.Column("videos_document_id", sa.Uuid(), nullable=False),
        sa.Column("metrics_id", sa.Uuid(), nullable=False),
        sa.Column("scraped_at", sa.DateTime(timezone=True), nullable=False),
        *_audit_columns(),
        sa.ForeignKeyConstraint(["profile_id"], ["private.tiktok_profiles.id"]),
        sa.ForeignKeyConstraint(
            ["videos_document_id"], ["private.tiktok_videos_documents.id"]
        ),
        sa.ForeignKeyConstraint(["metrics_id"], ["private.tiktok_metrics.id"]),
        sa.PrimaryKeyConstraint("id"),
        schema="private",
    )
    op.create_index(
        "idx_tiktok_profile_snapshots_profile_scraped_at",
        "tiktok_profile_snapshots",
        ["profile_id", "scraped_at"],
        schema="private",
    )
    op.create_table(
        "tiktok_scrape_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_user_id", sa.Uuid(), nullable=False),
        sa.Column("execution_mode", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("worker_id", sa.String(length=255), nullable=True),
        sa.Column("leased_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", _jsonb(), nullable=False),
        sa.Column("summary", _jsonb(), nullable=True),
        sa.Column("references", _jsonb(), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.String(), nullable=True),
        sa.Column("notification_id", sa.String(length=255), nullable=True),
        *_audit_columns(),
        sa.ForeignKeyConstraint(["owner_user_id"], ["private.user.id"]),
        sa.PrimaryKeyConstraint("id"),
        schema="private",
    )
    op.create_index(
        "idx_tiktok_scrape_jobs_owner_created_at",
        "tiktok_scrape_jobs",
        ["owner_user_id", "created_at"],
        schema="private",
    )
    op.create_index(
        "idx_tiktok_scrape_jobs_status_created_at",
        "tiktok_scrape_jobs",
        ["status", "created_at"],
        schema="private",
    )
    op.create_index(
        "idx_tiktok_scrape_jobs_expires_at",
        "tiktok_scrape_jobs",
        ["expires_at"],
        schema="private",
    )

    # Expired jobs are deleted every hour, as with Instagram.
    _run_if_pg_cron_exists(_UNSCHEDULE_JOB_CLEANUP + _SCHEDULE_JOB_CLEANUP)


def downgrade() -> None:
    _run_if_pg_cron_exists(_UNSCHEDULE_JOB_CLEANUP)

    op.drop_table("tiktok_scrape_jobs", schema="private")
    op.drop_table("tiktok_profile_snapshots", schema="private")
    op.drop_table("tiktok_metrics", schema="private")
    op.drop_table("tiktok_videos_documents", schema="private")
    op.drop_table("tiktok_profiles", schema="private")
