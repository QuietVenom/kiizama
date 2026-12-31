from __future__ import annotations

from types import SimpleNamespace
from typing import Any, cast

import pytest
from apify_client.errors import ApifyApiError
from kiizama_scrape_core.tiktok.apify import (
    APIFY_TIKTOK_BACKUP_ACTOR_ID,
    APIFY_TIKTOK_MAIN_ACTOR_ID,
    ApifyTikTokProfileScraper,
)
from kiizama_scrape_core.tiktok.schemas import TikTokScrapeResponse
from kiizama_scrape_core.tiktok.service import NOT_FOUND_ERROR, UNRESOLVED_ERROR


class FakeApifyClient:
    """Answer each actor with its configured items, or raise its error."""

    def __init__(self, *, main: Any, backup: Any) -> None:
        self.answers = {
            APIFY_TIKTOK_MAIN_ACTOR_ID: main,
            APIFY_TIKTOK_BACKUP_ACTOR_ID: backup,
        }
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def actor(self, actor_id: str) -> Any:
        async def call(*, run_input: dict[str, Any], **_: Any) -> dict[str, Any]:
            self.calls.append((actor_id, run_input))
            if isinstance(self.answers[actor_id], Exception):
                raise self.answers[actor_id]
            return {"id": "run", "status": "SUCCEEDED", "defaultDatasetId": actor_id}

        return SimpleNamespace(call=call)

    def dataset(self, dataset_id: str) -> Any:
        async def list_items() -> Any:
            return SimpleNamespace(items=self.answers[dataset_id])

        return SimpleNamespace(list_items=list_items)


def main_profile(username: str, **changes: Any) -> dict[str, Any]:
    return {
        "dataType": "profile",
        "input": username,
        "id": f"id-{username}",
        "username": username,
        "nickname": username.title(),
        "bio": "Bio",
        "bioLink": "Example.com",
        "verified": True,
        "isPrivate": False,
        "avatarUrl": "https://cdn.example.test/avatar.jpg",
        "followers": 184637,
        "following": 121,
        "likes": 1736176,
        "videos": 1113,
        **changes,
    }


def main_video(username: str, day: int, **changes: Any) -> dict[str, Any]:
    return {
        "dataType": "video",
        "sourceInput": username,
        "id": f"{username}-{day}",
        "url": f"https://www.tiktok.com/@{username}/video/{day}",
        "text": f"Video {day}",
        "createTimeISO": f"2026-12-{day:02}T10:00:00.000Z",
        "duration": 30,
        "hashtags": ["ai"],
        "mentions": ["friend"],
        "isPinned": False,
        "isAd": False,
        "playCount": 1000,
        "diggCount": 60,
        "commentCount": 5,
        "shareCount": 5,
        "collectCount": 30,
        **changes,
    }


def backup_author(username: str, **changes: Any) -> dict[str, Any]:
    return {
        "id": f"id-{username}",
        "name": username,
        "nickName": username.title(),
        "signature": "Bio",
        "bioLink": "https://example.com",
        "avatar": "https://cdn.example.test/avatar.jpg",
        "verified": False,
        "privateAccount": False,
        "fans": 184600,
        "following": 121,
        "heart": 1700000,
        "video": 1113,
        **changes,
    }


def backup_video(username: str, day: int, **changes: Any) -> dict[str, Any]:
    return {
        "input": username,
        "authorMeta": backup_author(username),
        "id": f"{username}-{day}",
        "webVideoUrl": f"https://www.tiktok.com/@{username}/video/{day}",
        "text": f"Video {day}",
        "createTimeISO": f"2026-12-{day:02}T10:00:00.000Z",
        "videoMeta": {"duration": 0},
        "hashtags": [{"id": None, "name": "ai"}],
        "mentions": ["@friend"],
        "isPinned": False,
        "isAd": True,
        "playCount": 1000,
        "diggCount": 60,
        "commentCount": 5,
        "shareCount": 5,
        "collectCount": 30,
        **changes,
    }


async def scrape(
    usernames: list[str], *, main: Any, backup: Any = ()
) -> tuple[TikTokScrapeResponse, FakeApifyClient]:
    client = FakeApifyClient(main=main, backup=backup)
    scraper = ApifyTikTokProfileScraper(api_token="test-token", usernames=usernames)
    scraper._client = cast(Any, client)
    return await scraper.run(), client


@pytest.mark.anyio
async def test_complete_profile_uses_only_the_main_actor() -> None:
    response, client = await scrape(
        ["@Creator"],
        main=[
            *[main_video("creator", day) for day in range(1, 15)],
            main_video("creator", 20, isPinned=True),
            main_profile("creator"),
        ],
    )

    result = response.results["creator"]
    assert response.error is None
    assert result.success is True
    assert result.profile is not None
    assert result.profile.model_dump() == {
        "id": "id-creator",
        "username": "creator",
        "full_name": "Creator",
        "biography": "Bio",
        "external_url": "https://Example.com",
        "profile_pic_url": "https://cdn.example.test/avatar.jpg",
        "is_private": False,
        "is_verified": True,
        "follower_count": 184637,
        "following_count": 121,
        "like_count": 1736176,
        "video_count": 1113,
    }
    # The 12 most recent videos, without the pinned one.
    assert [video.id for video in result.videos] == [
        f"creator-{day}" for day in range(14, 2, -1)
    ]
    assert result.metrics.total_views == 12_000
    assert result.metrics.avg_views == 1000
    assert result.metrics.engagement_rate == pytest.approx(0.07)
    assert result.metrics.save_rate == pytest.approx(0.03)
    assert client.calls == [
        (
            APIFY_TIKTOK_MAIN_ACTOR_ID,
            {
                "profiles": ["creator"],
                "maxVideosPerProfile": 12,
                "excludePinnedPosts": True,
            },
        )
    ]


@pytest.mark.anyio
async def test_backup_actor_resolves_only_what_the_main_one_left() -> None:
    response, client = await scrape(
        ["creator", "missed", "invented"],
        main=[main_profile("creator"), main_video("creator", 1)],
        backup=[
            backup_video("missed", 1),
            backup_video("missed", 2, isPinned=True),
            {"input": "invented", "error": "Not here", "errorCode": "NOT_FOUND"},
        ],
    )

    assert [actor_id for actor_id, _ in client.calls] == [
        APIFY_TIKTOK_MAIN_ACTOR_ID,
        APIFY_TIKTOK_BACKUP_ACTOR_ID,
    ]
    assert client.calls[1][1]["profiles"] == ["missed", "invented"]
    assert client.calls[1][1]["resultsPerPage"] == 12
    assert response.results["creator"].success is True

    missed = response.results["missed"]
    assert missed.success is True
    assert missed.profile is not None
    assert missed.profile.follower_count == 184600
    assert missed.profile.like_count == 1700000
    assert len(missed.videos) == 1
    assert missed.videos[0].url == "https://www.tiktok.com/@missed/video/1"
    assert missed.videos[0].duration_seconds is None
    assert missed.videos[0].hashtags == ["ai"]
    assert missed.videos[0].mentions == ["friend"]
    assert missed.videos[0].is_ad is True

    assert response.results["invented"].success is False
    assert response.results["invented"].error == NOT_FOUND_ERROR


@pytest.mark.anyio
@pytest.mark.parametrize("source", ["main", "backup"])
async def test_private_and_empty_accounts_are_successful(source: str) -> None:
    if source == "main":
        answers: dict[str, Any] = {
            "main": [
                main_profile("hidden", isPrivate=True, likes=0, videos=0),
                main_profile("empty", likes=0, videos=0, bioLink=None),
            ]
        }
    else:
        answers = {
            "main": [],
            "backup": [
                {
                    "input": "hidden",
                    "authorMeta": backup_author("hidden", privateAccount=True),
                    "note": "Profile is private",
                },
                {
                    "input": "empty",
                    "authorMeta": backup_author("empty", bioLink=None),
                    "note": "Profile has no videos (or is behind a login wall)",
                },
            ],
        }

    response, _ = await scrape(["hidden", "empty"], **answers)

    hidden, empty = response.results["hidden"], response.results["empty"]
    assert hidden.success is True
    assert hidden.profile is not None and hidden.profile.is_private is True
    assert empty.success is True
    assert empty.profile is not None and empty.profile.external_url is None
    assert empty.videos == []
    assert empty.metrics.engagement_rate is None
    assert empty.metrics.save_rate is None


@pytest.mark.anyio
async def test_false_zeros_are_requested_again() -> None:
    zeros = main_profile("creator", followers=0, following=0)

    recovered, client = await scrape(
        ["creator"], main=[zeros], backup=[backup_video("creator", 1)]
    )
    persistent, _ = await scrape(
        ["creator"],
        main=[zeros],
        backup=[
            {
                "input": "creator",
                "authorMeta": backup_author("creator", fans=0, following=0),
            }
        ],
    )

    assert len(client.calls) == 2
    profile = recovered.results["creator"].profile
    assert profile is not None and profile.follower_count == 184600
    assert persistent.results["creator"].success is False
    assert persistent.results["creator"].error == UNRESOLVED_ERROR


@pytest.mark.anyio
async def test_missing_totals_and_unanswered_usernames_are_failures() -> None:
    response, _ = await scrape(
        ["incomplete", "silent"],
        main=[main_profile("incomplete", followers=None)],
        backup=[backup_video("someone_else", 1)],
    )

    assert response.error == UNRESOLVED_ERROR
    assert {name: result.error for name, result in response.results.items()} == {
        "incomplete": UNRESOLVED_ERROR,
        "silent": UNRESOLVED_ERROR,
    }


@pytest.mark.anyio
async def test_backup_actor_still_runs_when_the_main_one_no_longer_exists() -> None:
    rejected = ApifyApiError.__new__(ApifyApiError)
    Exception.__init__(rejected, "Actor was not found")
    rejected.status_code = 404

    response, client = await scrape(
        ["creator"], main=rejected, backup=[backup_video("creator", 1)]
    )

    assert len(client.calls) == 2
    assert response.results["creator"].success is True
