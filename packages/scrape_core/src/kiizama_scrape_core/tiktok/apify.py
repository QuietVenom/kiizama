"""Retrieve TikTok profiles with a main Apify actor and a backup one.

Each actor answers with its own fields, so each one has its own input and mapping.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from apify_client import ApifyClientAsync
from pydantic import ValidationError

from ..apify_runs import normalize_usernames, resolve_usernames, run_actor
from .metrics import calculate_tiktok_metrics
from .schemas import (
    TikTokProfile,
    TikTokProfileResult,
    TikTokScrapeResponse,
    TikTokVideo,
)
from .service import NOT_FOUND_ERROR, UNRESOLVED_ERROR

APIFY_TIKTOK_MAIN_ACTOR_ID = "socialscrapers/tiktok-profile-scraper"
APIFY_TIKTOK_BACKUP_ACTOR_ID = "clockworks/tiktok-profile-scraper"
TIKTOK_VIDEOS_PER_PROFILE = 12
_BACKUP_NOT_FOUND_CODE = "NOT_FOUND"


class ApifyTikTokProfileScraper:
    def __init__(self, *, api_token: str, usernames: list[str]) -> None:
        cleaned_token = api_token.strip()
        if not cleaned_token:
            raise ValueError("api_token is required")

        self.usernames = normalize_usernames(usernames)
        self.logger = logging.getLogger(__name__)
        self._client = ApifyClientAsync(cleaned_token)

    async def run(self) -> TikTokScrapeResponse:
        if not self.usernames:
            return TikTokScrapeResponse(error="No usernames provided")

        resolved, error = await resolve_usernames(
            self.usernames,
            attempts=[self._fetch_from_main_actor, self._fetch_from_backup_actor],
            unresolved_error=UNRESOLVED_ERROR,
            logger=self.logger,
        )
        return TikTokScrapeResponse(
            results={
                username: resolved.get(username) or TikTokProfileResult(error=error)
                for username in self.usernames
            },
            error=None if resolved else error,
        )

    async def _fetch_from_main_actor(
        self, usernames: list[str]
    ) -> dict[str, TikTokProfileResult]:
        items = await run_actor(
            self._client,
            actor_id=APIFY_TIKTOK_MAIN_ACTOR_ID,
            run_input={
                "profiles": usernames,
                "maxVideosPerProfile": TIKTOK_VIDEOS_PER_PROFILE,
                "excludePinnedPosts": True,
            },
            logger=self.logger,
        )
        # Nonexistent accounts are omitted here; the backup actor confirms them.
        return self._build_results(
            usernames,
            profiles=[
                (item.get("input"), item)
                for item in items
                if item.get("dataType") == "profile"
            ],
            videos=[
                (item.get("sourceInput"), item)
                for item in items
                if item.get("dataType") == "video"
            ],
            map_profile=_map_main_profile,
            map_video=_map_main_video,
        )

    async def _fetch_from_backup_actor(
        self, usernames: list[str]
    ) -> dict[str, TikTokProfileResult]:
        items = await run_actor(
            self._client,
            actor_id=APIFY_TIKTOK_BACKUP_ACTOR_ID,
            run_input={
                "profiles": usernames,
                "profileScrapeSections": ["videos"],
                "profileSorting": "latest",
                "resultsPerPage": TIKTOK_VIDEOS_PER_PROFILE,
                "excludePinnedPosts": True,
            },
            logger=self.logger,
        )
        results = {
            username: TikTokProfileResult(error=NOT_FOUND_ERROR)
            for item in items
            if item.get("errorCode") == _BACKUP_NOT_FOUND_CODE
            and (username := _normalize_key(item.get("input"))) in usernames
        }
        # Every video repeats its author; accounts without videos return only that.
        results.update(
            self._build_results(
                usernames,
                profiles=[
                    (item.get("input"), item["authorMeta"])
                    for item in items
                    if isinstance(item.get("authorMeta"), dict)
                ],
                videos=[
                    (item.get("input"), item)
                    for item in items
                    if item.get("webVideoUrl")
                ],
                map_profile=_map_backup_profile,
                map_video=_map_backup_video,
            )
        )
        return results

    def _build_results(
        self,
        usernames: list[str],
        *,
        profiles: list[tuple[Any, dict[str, Any]]],
        videos: list[tuple[Any, dict[str, Any]]],
        map_profile: Callable[[dict[str, Any]], TikTokProfile],
        map_video: Callable[[dict[str, Any]], TikTokVideo],
    ) -> dict[str, TikTokProfileResult]:
        """Return only the requested usernames with trustworthy profile data."""
        results: dict[str, TikTokProfileResult] = {}
        for raw_username, item in profiles:
            username = _normalize_key(raw_username)
            if username not in usernames or username in results:
                continue
            try:
                profile = map_profile(item)
            except ValidationError as exc:
                self.logger.warning(
                    "Ignoring a TikTok profile with %s invalid fields.",
                    exc.error_count(),
                )
                continue
            if _has_false_zeros(profile):
                self.logger.warning("Ignoring a TikTok profile with false zeros.")
                continue
            results[username] = TikTokProfileResult(success=True, profile=profile)

        for raw_username, item in videos:
            result = results.get(_normalize_key(raw_username))
            if result is None or item.get("isPinned"):
                continue
            try:
                result.videos.append(map_video(item))
            except ValidationError as exc:
                self.logger.warning(
                    "Ignoring a TikTok video with %s invalid fields.",
                    exc.error_count(),
                )

        for result in results.values():
            result.videos.sort(key=lambda video: video.published_at, reverse=True)
            del result.videos[TIKTOK_VIDEOS_PER_PROFILE:]
            result.metrics = calculate_tiktok_metrics(result.videos)
        return results


def _normalize_key(raw_username: Any) -> str:
    return str(raw_username or "").strip().removeprefix("@").lower()


def _has_false_zeros(profile: TikTokProfile) -> bool:
    """Actors sometimes report an active account without followers or following."""
    return (
        profile.follower_count == 0
        and profile.following_count == 0
        and (profile.like_count > 0 or profile.video_count > 0)
    )


def _normalize_link(link: Any) -> str | None:
    """Creators may write their link without a scheme, as in "example.com"."""
    if not isinstance(link, str) or not link.strip():
        return None
    link = link.strip()
    return (
        link if link.lower().startswith(("http://", "https://")) else f"https://{link}"
    )


def _map_main_profile(item: dict[str, Any]) -> TikTokProfile:
    return TikTokProfile.model_validate(
        {
            "id": item.get("id"),
            "username": _normalize_key(item.get("username")),
            "full_name": item.get("nickname"),
            "biography": item.get("bio"),
            "external_url": _normalize_link(item.get("bioLink")),
            "profile_pic_url": item.get("avatarUrl"),
            "is_private": bool(item.get("isPrivate")),
            "is_verified": bool(item.get("verified")),
            "follower_count": item.get("followers"),
            "following_count": item.get("following"),
            "like_count": item.get("likes"),
            "video_count": item.get("videos"),
        }
    )


def _map_backup_profile(author: dict[str, Any]) -> TikTokProfile:
    return TikTokProfile.model_validate(
        {
            "id": author.get("id"),
            "username": _normalize_key(author.get("name")),
            "full_name": author.get("nickName"),
            "biography": author.get("signature"),
            "external_url": _normalize_link(author.get("bioLink")),
            "profile_pic_url": author.get("avatar"),
            "is_private": bool(author.get("privateAccount")),
            "is_verified": bool(author.get("verified")),
            "follower_count": author.get("fans"),
            "following_count": author.get("following"),
            "like_count": author.get("heart"),
            "video_count": author.get("video"),
        }
    )


def _map_video(
    item: dict[str, Any], *, url: Any, duration: Any, hashtags: list[Any]
) -> TikTokVideo:
    """Map the fields that both actors name in the same way."""
    return TikTokVideo.model_validate(
        {
            "id": item.get("id"),
            "url": url,
            "caption": item.get("text"),
            "published_at": item.get("createTimeISO"),
            # Slideshows have no duration.
            "duration_seconds": duration or None,
            "hashtags": [tag for tag in hashtags if tag],
            "mentions": [
                name
                for mention in item.get("mentions") or []
                if (name := _normalize_key(mention))
            ],
            "is_ad": bool(item.get("isAd")),
            "view_count": item.get("playCount"),
            "like_count": item.get("diggCount"),
            "comment_count": item.get("commentCount"),
            "share_count": item.get("shareCount"),
            "save_count": item.get("collectCount"),
        }
    )


def _map_main_video(item: dict[str, Any]) -> TikTokVideo:
    return _map_video(
        item,
        url=item.get("url"),
        duration=item.get("duration"),
        hashtags=item.get("hashtags") or [],
    )


def _map_backup_video(item: dict[str, Any]) -> TikTokVideo:
    return _map_video(
        item,
        url=item.get("webVideoUrl"),
        duration=(item.get("videoMeta") or {}).get("duration"),
        hashtags=[tag.get("name") for tag in item.get("hashtags") or []],
    )


__all__ = [
    "APIFY_TIKTOK_BACKUP_ACTOR_ID",
    "APIFY_TIKTOK_MAIN_ACTOR_ID",
    "TIKTOK_VIDEOS_PER_PROFILE",
    "ApifyTikTokProfileScraper",
]
