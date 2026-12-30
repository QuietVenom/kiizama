from __future__ import annotations

from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from kiizama_scrape_core.profile_batches import select_usernames_to_refresh
from kiizama_scrape_core.tiktok.metrics import calculate_tiktok_metrics
from kiizama_scrape_core.tiktok.persistence import (
    NOT_SAVED_ERROR,
    SqlTikTokPersistence,
)
from kiizama_scrape_core.tiktok.schemas import (
    TikTokProfile,
    TikTokProfileResult,
    TikTokScrapeResponse,
    TikTokVideo,
)
from kiizama_scrape_core.tiktok.service import (
    NOT_FOUND_ERROR,
    should_refresh_profile,
)
from sqlmodel import Session, delete, select

from app.models import (
    IgProfile,
    TikTokMetricsRecord,
    TikTokProfileRecord,
    TikTokProfileSnapshot,
    TikTokVideosDocument,
)


def _clear_tables(db: Session) -> None:
    db.rollback()
    for model in (
        TikTokProfileSnapshot,
        TikTokVideosDocument,
        TikTokMetricsRecord,
        TikTokProfileRecord,
    ):
        db.exec(delete(model))
    db.exec(delete(IgProfile).where(IgProfile.ig_id == "same-name"))  # type: ignore[arg-type]
    db.commit()


@pytest.fixture(autouse=True)
def clean_tables(db: Session) -> Generator[None, None, None]:
    _clear_tables(db)
    yield
    _clear_tables(db)


def build_result(
    username: str, *, videos: int = 1, labels: bool = True, **profile: Any
) -> TikTokProfileResult:
    retrieved = [
        TikTokVideo(
            id=str(number),
            url=f"https://www.tiktok.com/@{username}/video/{number}",
            caption="Caption",
            published_at=datetime(2026, 12, number + 1, tzinfo=UTC),
            view_count=1000,
            like_count=60,
            comment_count=5,
            share_count=5,
            save_count=30,
        )
        for number in range(videos)
    ]
    return TikTokProfileResult(
        success=True,
        profile=TikTokProfile.model_validate(
            {
                "id": f"id-{username}",
                "username": username,
                "follower_count": 10,
                "following_count": 5,
                "like_count": 100,
                "video_count": videos,
                **profile,
            }
        ),
        videos=retrieved,
        metrics=calculate_tiktok_metrics(retrieved),
        ai_categories=["Technology / Gadgets"] if labels else [],
        ai_roles=["Entertainment"] if labels else [],
    )


async def save(db: Session, **results: TikTokProfileResult) -> TikTokScrapeResponse:
    return await SqlTikTokPersistence(session=db).persist_scrape_results(
        TikTokScrapeResponse(results=results)
    )


def stored_profile(db: Session, username: str) -> TikTokProfileRecord:
    db.expire_all()
    return db.exec(
        select(TikTokProfileRecord).where(TikTokProfileRecord.username == username)
    ).one()


@pytest.mark.anyio
async def test_saves_profile_videos_and_metrics_with_large_totals(db: Session) -> None:
    await save(db, creator=build_result("creator", videos=2, like_count=3_000_000_000))

    profile = stored_profile(db, "creator")
    snapshot = db.exec(select(TikTokProfileSnapshot)).one()
    videos = db.get(TikTokVideosDocument, snapshot.videos_document_id)
    metrics = db.get(TikTokMetricsRecord, snapshot.metrics_id)

    assert profile.like_count == 3_000_000_000
    assert snapshot.profile_id == profile.id
    assert snapshot.scraped_at == profile.updated_at
    assert videos is not None and metrics is not None
    assert [video["save_count"] for video in videos.items] == [30, 30]
    assert metrics.total_views == 2000
    assert metrics.engagement_rate == pytest.approx(0.07)
    assert metrics.save_rate == pytest.approx(0.03)


@pytest.mark.anyio
async def test_new_retrieval_replaces_the_previous_one(db: Session) -> None:
    await save(db, creator=build_result("creator", videos=2))
    first = stored_profile(db, "creator")
    first_id, first_date = first.id, first.updated_at

    # The analysis failed this time, and the account has no videos left.
    await save(
        db, creator=build_result("creator", videos=0, labels=False, follower_count=20)
    )

    profile = stored_profile(db, "creator")
    metrics = db.exec(select(TikTokMetricsRecord)).one()
    assert profile.id == first_id
    assert profile.updated_at > first_date
    assert profile.follower_count == 20
    assert profile.ai_categories == ["Technology / Gadgets"]
    assert profile.ai_roles == ["Entertainment"]
    assert db.exec(select(TikTokProfileSnapshot)).one().profile_id == first_id
    assert db.exec(select(TikTokVideosDocument)).one().items == []
    assert metrics.total_videos == 0
    assert metrics.engagement_rate is None
    assert metrics.save_rate is None


@pytest.mark.anyio
async def test_one_profile_that_cannot_be_saved_does_not_affect_the_rest(
    db: Session,
) -> None:
    response = await save(
        db,
        broken=build_result("broken", full_name="x" * 300),
        creator=build_result("creator"),
        invented=TikTokProfileResult(error=NOT_FOUND_ERROR),
    )

    assert response.results["broken"].success is False
    assert response.results["broken"].error == NOT_SAVED_ERROR
    assert response.results["creator"].success is True
    assert response.results["invented"].error == NOT_FOUND_ERROR
    assert db.exec(select(TikTokProfileRecord.username)).all() == ["creator"]


@pytest.mark.anyio
async def test_reused_username_belongs_to_its_new_account(db: Session) -> None:
    await save(db, creator=build_result("creator", id="old"))
    old_date = stored_profile(db, "creator").updated_at

    await save(db, creator=build_result("creator", id="new"))

    assert stored_profile(db, "creator").tiktok_id == "new"
    displaced = stored_profile(db, "__stale__old")
    assert displaced.tiktok_id == "old"
    # Only a successful retrieval of that account may change its date.
    assert displaced.updated_at == old_date


@pytest.mark.anyio
async def test_same_username_on_instagram_is_independent(db: Session) -> None:
    db.add(IgProfile(ig_id="same-name", username="creator", follower_count=7))
    db.commit()

    await save(db, creator=build_result("creator", follower_count=20))

    db.expire_all()
    instagram = db.exec(select(IgProfile).where(IgProfile.ig_id == "same-name")).one()
    assert instagram.username == "creator"
    assert instagram.follower_count == 7
    assert stored_profile(db, "creator").follower_count == 20


@pytest.mark.anyio
async def test_only_missing_or_expired_profiles_are_requested(db: Session) -> None:
    await save(db, current=build_result("current"), expired=build_result("expired"))
    current, expired = stored_profile(db, "current"), stored_profile(db, "expired")
    now = datetime.now(UTC)
    current.updated_at = now - timedelta(hours=23, minutes=59)
    expired.updated_at = now - timedelta(hours=24)
    db.add_all([current, expired])
    db.commit()

    requested = ["current", "expired", "unknown"]
    stored = await SqlTikTokPersistence(session=db).get_profiles_by_usernames(requested)

    assert select_usernames_to_refresh(
        requested, stored, should_refresh=should_refresh_profile
    ) == ["expired", "unknown"]
