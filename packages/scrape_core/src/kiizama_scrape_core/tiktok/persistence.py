from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, cast

from sqlmodel import Session, select

from ..ig_scraper_v2.sqlmodels import utcnow
from .schemas import TikTokProfile, TikTokProfileResult, TikTokScrapeResponse
from .sqlmodels import (
    TikTokMetricsRecord,
    TikTokProfileRecord,
    TikTokProfileSnapshot,
    TikTokVideosDocument,
)

NOT_SAVED_ERROR = "TikTok profile could not be saved"

logger = logging.getLogger(__name__)


class SqlTikTokPersistence:
    def __init__(self, *, session: Session) -> None:
        self._session = session

    async def get_profiles_by_usernames(
        self, usernames: list[str]
    ) -> list[dict[str, Any]]:
        if not usernames:
            return []
        username_column = cast(Any, TikTokProfileRecord.username)
        records = self._session.exec(
            select(TikTokProfileRecord).where(username_column.in_(usernames))
        ).all()
        return [record.model_dump() for record in records]

    async def persist_scrape_results(
        self, response: TikTokScrapeResponse
    ) -> TikTokScrapeResponse:
        """Save the successful profiles; one that fails does not affect the rest."""
        now = utcnow()
        for result in response.results.values():
            if not result.success or result.profile is None:
                continue
            try:
                with self._session.begin_nested():
                    self._save_profile(result.profile, result, now=now)
            except Exception:
                logger.exception("A TikTok profile could not be saved.")
                result.success = False
                result.error = NOT_SAVED_ERROR
        self._session.commit()
        return response

    def _save_profile(
        self, profile: TikTokProfile, result: TikTokProfileResult, *, now: datetime
    ) -> None:
        self._release_username(profile)

        values = profile.model_dump(exclude={"id"})
        record = self._session.exec(
            select(TikTokProfileRecord).where(
                TikTokProfileRecord.tiktok_id == profile.id
            )
        ).first()
        if record is None:
            record = TikTokProfileRecord(tiktok_id=profile.id, created_at=now, **values)
        else:
            record.sqlmodel_update(values)
        # Empty labels mean the analysis failed: keep the previous ones.
        if result.ai_categories:
            record.ai_categories = result.ai_categories
        if result.ai_roles:
            record.ai_roles = result.ai_roles
        record.updated_at = now
        self._session.add(record)
        self._session.flush()

        # Each retrieval replaces the previous one, as with Instagram.
        snapshot = self._session.exec(
            select(TikTokProfileSnapshot)
            .where(TikTokProfileSnapshot.profile_id == record.id)
            .order_by(cast(Any, TikTokProfileSnapshot.scraped_at).desc())
        ).first()
        videos = snapshot and self._session.get(
            TikTokVideosDocument, snapshot.videos_document_id
        )
        metrics = snapshot and self._session.get(
            TikTokMetricsRecord, snapshot.metrics_id
        )

        videos = videos or TikTokVideosDocument(profile_id=record.id, created_at=now)
        videos.items = [video.model_dump(mode="json") for video in result.videos]
        videos.updated_at = now

        metrics = metrics or TikTokMetricsRecord(created_at=now)
        metrics.sqlmodel_update(result.metrics.model_dump())
        metrics.updated_at = now
        self._session.add_all([videos, metrics])
        self._session.flush()

        snapshot = snapshot or TikTokProfileSnapshot(
            profile_id=record.id,
            videos_document_id=videos.id,
            metrics_id=metrics.id,
            created_at=now,
        )
        snapshot.scraped_at = now
        snapshot.updated_at = now
        self._session.add(snapshot)
        self._session.flush()

    def _release_username(self, profile: TikTokProfile) -> None:
        """Free a username that another stored account used before."""
        previous_owner = self._session.exec(
            select(TikTokProfileRecord).where(
                TikTokProfileRecord.username == profile.username,
                TikTokProfileRecord.tiktok_id != profile.id,
            )
        ).first()
        if previous_owner is not None:
            previous_owner.username = f"__stale__{previous_owner.tiktok_id}"
            self._session.add(previous_owner)
            self._session.flush()


__all__ = ["NOT_SAVED_ERROR", "SqlTikTokPersistence"]
