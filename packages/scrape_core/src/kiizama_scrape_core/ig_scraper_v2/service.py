from __future__ import annotations

import re

from ..profile_batches import resolve_username_outcomes, select_usernames_to_refresh
from .ports import InstagramProfileAnalysisService, InstagramScrapePersistence
from .schemas import (
    InstagramBatchCountersSchema,
    InstagramBatchScrapeRequest,
    InstagramBatchScrapeResponse,
    InstagramBatchScrapeSummaryResponse,
    InstagramBatchUsernameStatus,
)
from .utils import should_refresh_profile

NOT_FOUND_ERROR = "Instagram username does not exist"
INSTAGRAM_USERNAME_RE = re.compile(r"^(?!.*\.\.)(?!\.)(?!.*\.$)[a-z0-9._]{1,30}$")


def is_valid_instagram_username(username: str) -> bool:
    return bool(INSTAGRAM_USERNAME_RE.fullmatch(username))


async def prepare_scrape_batch_payload(
    payload: InstagramBatchScrapeRequest,
    persistence: InstagramScrapePersistence,
) -> tuple[InstagramBatchScrapeRequest, InstagramBatchScrapeResponse | None]:
    requested_usernames = payload.usernames
    if not requested_usernames:
        return payload, InstagramBatchScrapeResponse(
            counters=InstagramBatchCountersSchema(requested=0)
        )

    existing_profiles = await persistence.get_profiles_by_usernames(requested_usernames)
    usernames_to_scrape = select_usernames_to_refresh(
        requested_usernames,
        existing_profiles,
        should_refresh=should_refresh_profile,
    )
    if not usernames_to_scrape:
        return payload, InstagramBatchScrapeResponse(
            counters=InstagramBatchCountersSchema(requested=0)
        )

    return payload.model_copy(update={"usernames": usernames_to_scrape}), None


def build_batch_scrape_summary(
    payload: InstagramBatchScrapeRequest,
    scrape_payload: InstagramBatchScrapeRequest,
    response: InstagramBatchScrapeResponse | None,
    *,
    early_response: InstagramBatchScrapeResponse | None = None,
) -> InstagramBatchScrapeSummaryResponse:
    scraped_usernames = scrape_payload.usernames
    if response is None and early_response is not None:
        scraped_usernames = []

    outcomes = resolve_username_outcomes(
        payload.usernames,
        scraped_usernames,
        response.results if response else {},
        not_found_error=NOT_FOUND_ERROR,
    )
    counters_source = response or early_response
    counters = (
        counters_source.counters
        if counters_source
        else InstagramBatchCountersSchema(requested=0)
    )
    error = counters_source.error if counters_source else None

    return InstagramBatchScrapeSummaryResponse(
        usernames=[
            InstagramBatchUsernameStatus(
                username=outcome.username,
                status=outcome.status,
                error=outcome.error,
            )
            for outcome in outcomes
        ],
        counters=counters,
        error=error,
    )


async def enrich_with_ai_analysis(
    response: InstagramBatchScrapeResponse,
    *,
    analysis_service: InstagramProfileAnalysisService,
) -> InstagramBatchScrapeResponse:
    return await analysis_service.enrich_scrape_response(response)


async def persist_scrape_results_to_db(
    response: InstagramBatchScrapeResponse,
    *,
    persistence: InstagramScrapePersistence,
) -> InstagramBatchScrapeResponse:
    return await persistence.persist_scrape_results(response)


__all__ = [
    "INSTAGRAM_USERNAME_RE",
    "NOT_FOUND_ERROR",
    "build_batch_scrape_summary",
    "enrich_with_ai_analysis",
    "is_valid_instagram_username",
    "persist_scrape_results_to_db",
    "prepare_scrape_batch_payload",
]
