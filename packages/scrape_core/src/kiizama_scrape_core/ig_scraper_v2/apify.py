from __future__ import annotations

import logging
from typing import Any

from apify_client import ApifyClientAsync
from apify_client.errors import ApifyApiError
from pydantic import (
    AliasChoices,
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
)

from .metrics import calculate_metrics_from_scrape
from .schemas import InstagramBatchScrapeRequest, InstagramBatchScrapeResponse
from .service import NOT_FOUND_ERROR

APIFY_INSTAGRAM_PROFILE_SCRAPER_ACTOR_ID = "apify/instagram-profile-scraper"
APIFY_MAX_USERNAMES = 10
# One initial run plus one more with only the usernames it left unresolved.
APIFY_MAX_RUNS_PER_BATCH = 2
APIFY_RUN_TIMEOUT_SECONDS = 120
# Slightly longer than the run, in case Apify never reports a final status.
APIFY_RUN_WAIT_SECONDS = 150
APIFY_NOT_FOUND_ITEM_ERROR = "not_found"
UNRESOLVED_ERROR = "Instagram profile could not be retrieved"
_APIFY_FINAL_STATUSES = frozenset({"SUCCEEDED", "FAILED", "TIMED-OUT", "ABORTED"})
_APIFY_TEMPORARY_CLIENT_ERRORS = frozenset({408, 429})
_APIFY_MEDIA_TYPE_MAP = {
    "Image": 1,
    "Video": 2,
    "Sidecar": 8,
}


class ApifyInstagramExternalUrl(BaseModel):
    title: str | None = None
    url: str | None = None

    model_config = ConfigDict(extra="ignore")


class ApifyInstagramTaggedUser(BaseModel):
    username: str | None = None

    model_config = ConfigDict(extra="ignore")


class ApifyInstagramLatestPost(BaseModel):
    short_code: str | None = Field(
        default=None,
        validation_alias=AliasChoices("shortCode", "short_code"),
    )
    caption: str | None = None
    comments_count: int | None = Field(
        default=None,
        validation_alias=AliasChoices("commentsCount", "comments_count"),
    )
    likes_count: int | None = Field(
        default=None,
        validation_alias=AliasChoices("likesCount", "likes_count"),
    )
    tagged_users: list[ApifyInstagramTaggedUser] = Field(
        default_factory=list,
        validation_alias=AliasChoices("taggedUsers", "tagged_users"),
    )
    type: str | None = None

    model_config = ConfigDict(extra="ignore")

    @field_validator("likes_count")
    @classmethod
    def hide_negative_likes(cls, value: int | None) -> int | None:
        """Apify reports -1 when the account hides its likes."""
        return None if value is not None and value < 0 else value


class ApifyInstagramRelatedProfile(BaseModel):
    username: str | None = None
    id: str | int | None = None
    full_name: str | None = Field(
        default=None,
        validation_alias=AliasChoices("fullName", "full_name"),
    )
    profile_pic_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("profilePicUrl", "profile_pic_url"),
    )

    model_config = ConfigDict(extra="ignore")


class ApifyInstagramProfileItem(BaseModel):
    id: str | int | None = None
    username: str | None = None
    error: str | None = None
    full_name: str | None = Field(
        default=None,
        validation_alias=AliasChoices("fullName", "full_name"),
    )
    biography: str | None = None
    private: bool | None = None
    verified: bool | None = None
    profile_pic_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("profilePicUrl", "profile_pic_url"),
    )
    external_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("externalUrl", "external_url"),
    )
    followers_count: int | None = Field(
        default=None,
        validation_alias=AliasChoices("followersCount", "followers_count"),
    )
    follows_count: int | None = Field(
        default=None,
        validation_alias=AliasChoices("followsCount", "follows_count"),
    )
    posts_count: int | None = Field(
        default=None,
        validation_alias=AliasChoices("postsCount", "posts_count"),
    )
    external_urls: list[ApifyInstagramExternalUrl] = Field(
        default_factory=list,
        validation_alias=AliasChoices("externalUrls", "external_urls"),
    )
    business_category_name: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "businessCategoryName",
            "business_category_name",
        ),
    )
    latest_posts: list[ApifyInstagramLatestPost] = Field(
        default_factory=list,
        validation_alias=AliasChoices("latestPosts", "latest_posts"),
    )
    related_profiles: list[ApifyInstagramRelatedProfile] = Field(
        default_factory=list,
        validation_alias=AliasChoices("relatedProfiles", "related_profiles"),
    )

    model_config = ConfigDict(extra="ignore")

    @property
    def normalized_username(self) -> str | None:
        if not isinstance(self.username, str):
            return None
        username = self.username.strip().lower()
        return username or None

    @property
    def normalized_id(self) -> str | None:
        if self.id is None:
            return None
        profile_id = str(self.id).strip()
        return profile_id or None

    def has_profile_data(self) -> bool:
        return self.normalized_id is not None and self.normalized_username is not None

    def is_not_found_item(self) -> bool:
        return not self.has_profile_data() and self.error == APIFY_NOT_FOUND_ITEM_ERROR


def _is_permanent_error(exc: Exception) -> bool:
    """Return whether repeating the request would fail for the same reason."""
    return (
        isinstance(exc, ApifyApiError)
        and 400 <= exc.status_code < 500
        and exc.status_code not in _APIFY_TEMPORARY_CLIENT_ERRORS
    )


class ApifyInstagramProfileScraper:
    """Fetch Instagram profiles from Apify and normalize them to our batch response."""

    def __init__(
        self,
        *,
        api_token: str,
        usernames: list[str],
        actor_id: str = APIFY_INSTAGRAM_PROFILE_SCRAPER_ACTOR_ID,
        include_about_section: bool = False,
    ) -> None:
        cleaned_token = api_token.strip()
        if not cleaned_token:
            raise ValueError("api_token is required")

        self.api_token = cleaned_token
        self.actor_id = actor_id.strip() or APIFY_INSTAGRAM_PROFILE_SCRAPER_ACTOR_ID
        self.include_about_section = include_about_section
        self.usernames = self._normalize_usernames(usernames)
        self.logger = logging.getLogger(
            "kiizama_scrape_core.ig_scraper_v2.ApifyInstagramProfileScraper"
        )
        self._client = ApifyClientAsync(self.api_token)

    @staticmethod
    def _normalize_usernames(usernames: list[str]) -> list[str]:
        normalized: list[str] = []
        seen: set[str] = set()

        for raw_username in usernames:
            if not isinstance(raw_username, str):
                continue

            username = raw_username.strip().removeprefix("@").lower()
            if not username or username in seen:
                continue

            seen.add(username)
            normalized.append(username)

            if len(normalized) >= APIFY_MAX_USERNAMES:
                break

        return normalized

    async def run(self) -> dict[str, Any]:
        if not self.usernames:
            return {
                "results": {},
                "counters": {
                    "requested": 0,
                    "successful": 0,
                    "failed": 0,
                    "not_found": 0,
                },
                "error": "No usernames provided",
            }

        results: dict[str, dict[str, Any]] = {}
        pending = self.usernames
        error = UNRESOLVED_ERROR

        for run_number in range(1, APIFY_MAX_RUNS_PER_BATCH + 1):
            if run_number > 1:
                self.logger.warning(
                    "Launching a second Apify run for %s unresolved usernames.",
                    len(pending),
                )
            try:
                items = await self._run_actor(pending)
            except Exception as exc:
                self.logger.exception("Apify profile scrape failed: %s", exc)
                error = str(exc) or UNRESOLVED_ERROR
                if _is_permanent_error(exc):
                    break
            else:
                error = UNRESOLVED_ERROR
                results.update(self._resolve_items(items))

            pending = [name for name in self.usernames if name not in results]
            if not pending:
                break

        if pending:
            self.logger.warning(
                "Apify left %s of %s usernames unresolved.",
                len(pending),
                len(self.usernames),
            )
        return self._build_response(results, unresolved_error=error)

    async def _run_actor(self, usernames: list[str]) -> list[dict[str, Any]]:
        """Run the actor once and return the items it produced, even if incomplete."""
        run = await self._client.actor(self.actor_id).call(
            run_input={
                "usernames": usernames,
                "includeAboutSection": self.include_about_section,
            },
            timeout_secs=APIFY_RUN_TIMEOUT_SECONDS,
            wait_secs=APIFY_RUN_WAIT_SECONDS,
        )
        if run is None:
            raise RuntimeError("Actor run failed.")

        status = run.get("status")
        if status != "SUCCEEDED":
            self.logger.warning("Apify run ended with status %s.", status)
        if status not in _APIFY_FINAL_STATUSES:
            await self._abort_run(run.get("id"))

        dataset_id = run.get("defaultDatasetId")
        if not dataset_id:
            raise RuntimeError("Actor run did not return a default dataset id.")

        return self._resolve_dataset_items(
            await self._client.dataset(dataset_id).list_items()
        )

    async def _abort_run(self, run_id: str | None) -> None:
        if not run_id:
            return
        try:
            await self._client.run(run_id).abort()
        except Exception as exc:
            self.logger.warning("Could not abort the Apify run: %s", exc)

    @staticmethod
    def _resolve_dataset_items(list_items_result: Any) -> list[dict[str, Any]]:
        if isinstance(list_items_result, dict):
            items = list_items_result.get("items", [])
        else:
            items = getattr(list_items_result, "items", [])
        return [item for item in items if isinstance(item, dict)]

    def _resolve_items(
        self, dataset_items: list[dict[str, Any]]
    ) -> dict[str, dict[str, Any]]:
        """Return only the usernames with a definitive outcome."""
        results: dict[str, dict[str, Any]] = {}

        for item in dataset_items:
            try:
                profile_item = ApifyInstagramProfileItem.model_validate(item)
            except ValidationError as exc:
                self.logger.warning(
                    "Ignoring an Apify item with %s invalid fields.", exc.error_count()
                )
                continue

            username = profile_item.normalized_username
            if username is None or username not in self.usernames:
                self.logger.warning(
                    "Ignoring an Apify item for an unrequested username (error=%s).",
                    profile_item.error,
                )
            elif profile_item.has_profile_data():
                results[username] = self._build_success_result(profile_item)
            elif profile_item.is_not_found_item():
                results.setdefault(
                    username, self._build_failed_result(username, NOT_FOUND_ERROR)
                )
            else:
                self.logger.warning(
                    "Apify item without profile data (error=%s).", profile_item.error
                )

        return results

    def _build_response(
        self,
        resolved: dict[str, dict[str, Any]],
        *,
        unresolved_error: str = UNRESOLVED_ERROR,
    ) -> dict[str, Any]:
        results = {
            username: resolved.get(username)
            or self._build_failed_result(username, unresolved_error)
            for username in self.usernames
        }

        successful_count = sum(
            1 for result in results.values() if result.get("success") is True
        )
        not_found_count = sum(
            1
            for result in results.values()
            if result.get("success") is False and result.get("error") == NOT_FOUND_ERROR
        )
        failed_count = len(results) - successful_count - not_found_count

        return {
            "results": results,
            "counters": {
                "requested": len(self.usernames),
                "successful": successful_count,
                "failed": failed_count,
                "not_found": not_found_count,
            },
            # A batch error discards every result, so it is only for empty batches.
            "error": None if resolved else unresolved_error,
        }

    def _build_success_result(self, item: ApifyInstagramProfileItem) -> dict[str, Any]:
        user = self._build_profile(item)
        posts = self._build_posts(item.latest_posts)
        reels: list[dict[str, Any]] = []
        recommended_users = self._build_recommended_users(item.related_profiles)
        scrape_result = {
            "user": user,
            "recommended_users": recommended_users,
            "posts": posts,
            "reels": reels,
            "success": True,
            "error": None,
            "ai_categories": [],
            "ai_roles": [],
            "ai_error": None,
        }
        scrape_result["metrics"] = calculate_metrics_from_scrape(scrape_result)
        return scrape_result

    @staticmethod
    def _build_profile(item: ApifyInstagramProfileItem) -> dict[str, Any]:
        bio_links: list[dict[str, Any]] = []
        for link in item.external_urls:
            if not isinstance(link.url, str) or not link.url.strip():
                continue
            title = link.title.strip() if isinstance(link.title, str) else ""
            bio_links.append({"title": title, "url": link.url.strip()})

        return {
            "id": item.normalized_id,
            "username": item.normalized_username,
            "full_name": (
                item.full_name.strip() if isinstance(item.full_name, str) else None
            ),
            "profile_pic_url": (
                item.profile_pic_url.strip()
                if isinstance(item.profile_pic_url, str)
                else None
            ),
            "biography": item.biography or "",
            "is_private": bool(item.private),
            "is_verified": bool(item.verified),
            "follower_count": item.followers_count,
            "following_count": item.follows_count,
            "media_count": item.posts_count,
            "external_url": (
                item.external_url.strip()
                if isinstance(item.external_url, str)
                else None
            ),
            "bio_links": bio_links,
            "category_name": (
                item.business_category_name.strip()
                if isinstance(item.business_category_name, str)
                else None
            ),
        }

    @staticmethod
    def _build_posts(raw_posts: list[ApifyInstagramLatestPost]) -> list[dict[str, Any]]:
        posts: list[dict[str, Any]] = []
        for post in raw_posts:
            code = post.short_code
            if not isinstance(code, str) or not code.strip():
                continue

            post_type = post.type
            posts.append(
                {
                    "code": code.strip(),
                    "caption_text": (
                        post.caption if isinstance(post.caption, str) else None
                    ),
                    "is_paid_partnership": None,
                    "coauthor_producers": [],
                    "comment_count": post.comments_count,
                    "like_count": post.likes_count,
                    "usertags": ApifyInstagramProfileScraper._build_post_usertags(
                        post.tagged_users
                    ),
                    "media_type": (
                        _APIFY_MEDIA_TYPE_MAP.get(post_type)
                        if isinstance(post_type, str)
                        else None
                    ),
                    "product_type": None,
                }
            )

        return posts

    @staticmethod
    def _build_post_usertags(
        raw_tagged_users: list[ApifyInstagramTaggedUser],
    ) -> list[str]:
        usernames: list[str] = []
        for tagged_user in raw_tagged_users:
            username = tagged_user.username
            if isinstance(username, str) and username.strip():
                usernames.append(username.strip().lower())
        return usernames

    @staticmethod
    def _build_recommended_users(
        raw_related_profiles: list[ApifyInstagramRelatedProfile],
    ) -> list[dict[str, Any]]:
        recommended_users: list[dict[str, Any]] = []
        for profile in raw_related_profiles:
            recommended_users.append(
                {
                    "username": (
                        profile.username.strip().lower()
                        if isinstance(profile.username, str)
                        else None
                    ),
                    "id": (str(profile.id).strip() if profile.id is not None else None),
                    "full_name": (
                        profile.full_name.strip()
                        if isinstance(profile.full_name, str)
                        else None
                    ),
                    "profile_pic_url": (
                        profile.profile_pic_url.strip()
                        if isinstance(profile.profile_pic_url, str)
                        else None
                    ),
                }
            )
        return recommended_users

    @staticmethod
    def _build_failed_result(username: str, error: str) -> dict[str, Any]:
        return {
            "user": {
                "id": None,
                "username": username,
                "full_name": None,
                "profile_pic_url": None,
                "biography": None,
                "is_private": None,
                "is_verified": None,
                "follower_count": None,
                "following_count": None,
                "media_count": None,
                "external_url": None,
                "bio_links": [],
                "category_name": None,
            },
            "recommended_users": [],
            "posts": [],
            "reels": [],
            "success": False,
            "error": error,
            "metrics": calculate_metrics_from_scrape({}),
            "ai_categories": [],
            "ai_roles": [],
            "ai_error": None,
        }

    @staticmethod
    def _safe_int(value: Any) -> int | None:
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            return value
        return None


class ApifyInstagramScraperBackend:
    """Adapt ApifyInstagramProfileScraper to the InstagramScraperBackend port."""

    def __init__(
        self,
        *,
        api_token: str,
        actor_id: str = APIFY_INSTAGRAM_PROFILE_SCRAPER_ACTOR_ID,
        include_about_section: bool = False,
    ) -> None:
        self.api_token = api_token
        self.actor_id = actor_id
        self.include_about_section = include_about_section

    async def scrape(
        self,
        request: InstagramBatchScrapeRequest,
    ) -> InstagramBatchScrapeResponse:
        scraper = ApifyInstagramProfileScraper(
            api_token=self.api_token,
            usernames=request.usernames,
            actor_id=self.actor_id,
            include_about_section=self.include_about_section,
        )
        return InstagramBatchScrapeResponse.model_validate(await scraper.run())


__all__ = [
    "APIFY_INSTAGRAM_PROFILE_SCRAPER_ACTOR_ID",
    "APIFY_MAX_USERNAMES",
    "ApifyInstagramExternalUrl",
    "ApifyInstagramLatestPost",
    "ApifyInstagramProfileScraper",
    "ApifyInstagramProfileItem",
    "ApifyInstagramRelatedProfile",
    "ApifyInstagramScraperBackend",
    "ApifyInstagramTaggedUser",
]
