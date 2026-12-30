from __future__ import annotations

import logging
import os
import socket
from datetime import UTC, datetime
from typing import Any

from kiizama_core.job_control import JobRuntimeHandle, JobWorkerRuntime
from kiizama_scrape_core.ig_scraper_v2 import (
    ApifyInstagramScraperBackend,
    InstagramScrapeJobExecutionResult,
    execute_scrape_job_payload_result,
)
from kiizama_scrape_core.ig_scraper_v2.feature_flags import (
    is_recommended_background_jobs_enabled,
)
from kiizama_scrape_core.ig_scraper_v2.jobs import APIFY_JOB_EXECUTION_MODE
from kiizama_scrape_core.ig_scraper_v2.persistence import (
    SqlInstagramScrapePersistenceV2,
)
from kiizama_scrape_core.ig_scraper_v2.recommended_jobs import (
    enqueue_internal_recommended_jobs,
    is_internal_recommended_job_payload,
    should_collect_recommended_usernames,
)
from kiizama_scrape_core.ig_scraper_v2.schemas import (
    InstagramBatchCountersSchema,
    InstagramBatchProfileResult,
    InstagramBatchScrapeRequest,
    InstagramBatchScrapeResponse,
    InstagramBatchScrapeSummaryResponse,
    InstagramBatchUsernameStatus,
    InstagramProfileSchema,
    InstagramScrapeJobTerminalizationRequest,
)
from kiizama_scrape_core.ig_scraper_v2.service import (
    build_batch_scrape_summary,
    prepare_scrape_batch_payload,
)
from sqlmodel import Session

from app.core.config import settings
from app.core.db import engine
from app.features.ig_scraper_jobs.repository import SqlJobProjectionRepository
from app.features.ig_scraper_jobs.service import (
    InstagramJobService,
    get_instagram_apify_job_control_repository,
    get_instagram_job_control_repository,
    get_instagram_user_events_repository,
)
from app.features.ig_scraper_v2_runtime import (
    BackendInstagramProfileAnalysisServiceV2,
)
from app.features.job_control.job_runner import (
    BackgroundJobRunner,
    TerminalJobStatus,
)

logger = logging.getLogger(__name__)


def _build_worker_id() -> str:
    return f"{settings.IG_SCRAPER_APIFY_WORKER_ID}:{socket.gethostname()}:{os.getpid()}"


def _build_exhausted_summary(
    payload: dict[str, Any],
    *,
    error: str | None = None,
) -> InstagramBatchScrapeSummaryResponse:
    request = InstagramBatchScrapeRequest.model_validate(payload)
    return InstagramBatchScrapeSummaryResponse(
        usernames=[
            InstagramBatchUsernameStatus(
                username=username,
                status="failed",
                error=error,
            )
            for username in request.usernames
        ],
        counters=InstagramBatchCountersSchema(
            requested=len(request.usernames),
            failed=len(request.usernames),
        ),
        error=error or "Max attempts reached before successful completion.",
    )


def _coerce_execution_result(result: Any) -> InstagramScrapeJobExecutionResult:
    if isinstance(result, InstagramScrapeJobExecutionResult):
        return result
    summary, error = result
    return InstagramScrapeJobExecutionResult(summary=summary, error=error)


class ApifyInstagramJobRunner(BackgroundJobRunner[InstagramBatchScrapeSummaryResponse]):
    def __init__(self) -> None:
        self._worker_id = _build_worker_id()
        self._repository = get_instagram_apify_job_control_repository()
        super().__init__(
            name="Apify Instagram",
            runtime=JobWorkerRuntime(
                repository=self._repository,
                worker_id=self._worker_id,
                lease_seconds=settings.IG_SCRAPER_APIFY_LEASE_SECONDS,
                heartbeat_seconds=settings.IG_SCRAPER_APIFY_HEARTBEAT_SECONDS,
                poll_seconds=settings.IG_SCRAPER_APIFY_POLL_SECONDS,
                reclaimed_message_count=1,
                new_message_count=1,
            ),
            max_concurrent_jobs=settings.IG_SCRAPER_APIFY_MAX_CONCURRENT_JOBS,
        )

    @property
    def _poll_seconds(self) -> float:
        return settings.IG_SCRAPER_APIFY_POLL_SECONDS

    @property
    def _max_attempts(self) -> int:
        return settings.IG_SCRAPER_APIFY_MAX_ATTEMPTS

    def _is_internal_job(self, payload: dict[str, Any]) -> bool:
        return is_internal_recommended_job_payload(payload)

    async def _run_job(
        self, handle: JobRuntimeHandle
    ) -> tuple[InstagramBatchScrapeSummaryResponse, str | None]:
        execution_result = _coerce_execution_result(
            await self._execute_job_payload(
                handle.message.payload,
                job_id=handle.job_id,
            )
        )
        if not self._is_internal_job(handle.message.payload):
            await self._enqueue_recommended_jobs(
                handle,
                execution_result=execution_result,
            )
        return execution_result.summary, execution_result.error

    async def _execute_job_payload(
        self,
        payload: dict[str, Any],
        *,
        job_id: str,
    ) -> InstagramScrapeJobExecutionResult:
        scraper_backend = self._build_scraper_backend()
        recommended_background_jobs_enabled = is_recommended_background_jobs_enabled(
            session_factory=lambda: Session(engine),
            logger=logger,
        )
        return await execute_scrape_job_payload_result(
            payload,
            session_factory=lambda: Session(engine),
            scraper_backend=scraper_backend,
            analysis_service=BackendInstagramProfileAnalysisServiceV2(),
            collect_recommended_usernames=should_collect_recommended_usernames(
                payload,
                feature_enabled=recommended_background_jobs_enabled,
            ),
        )

    async def _enqueue_recommended_jobs(
        self,
        handle: Any,
        *,
        execution_result: InstagramScrapeJobExecutionResult,
    ) -> None:
        if not execution_result.recommended_usernames:
            return
        try:
            count = await enqueue_internal_recommended_jobs(
                repository=self._repository,
                usernames=execution_result.recommended_usernames,
                origin_job_id=handle.job_id,
                origin_execution_mode=APIFY_JOB_EXECUTION_MODE,
                logger=logger,
            )
        except Exception:
            logger.exception(
                "Failed to enqueue recommended jobs for Apify scrape job %s.",
                handle.job_id,
            )
            return
        if count:
            logger.info(
                "Enqueued %s internal recommended Apify scrape jobs "
                "(origin_job_id=%s, usernames=%s).",
                count,
                handle.job_id,
                len(execution_result.recommended_usernames),
            )

    async def _build_terminal_failure_summary(
        self,
        payload: dict[str, Any],
        *,
        error: str,
    ) -> InstagramBatchScrapeSummaryResponse:
        original_request = InstagramBatchScrapeRequest.model_validate(payload)

        try:
            with Session(engine) as session:
                persistence = SqlInstagramScrapePersistenceV2(session=session)
                scrape_request, early_response = await prepare_scrape_batch_payload(
                    original_request.model_copy(deep=True),
                    persistence,
                )
        except Exception:
            return _build_exhausted_summary(payload, error=error)

        if early_response is not None:
            return build_batch_scrape_summary(
                original_request,
                scrape_request,
                response=None,
                early_response=early_response,
            ).model_copy(update={"error": error})

        failed_response = InstagramBatchScrapeResponse(
            results={
                username: InstagramBatchProfileResult(
                    success=False,
                    error=error,
                    user=InstagramProfileSchema(username=username),
                )
                for username in scrape_request.usernames
            },
            counters=InstagramBatchCountersSchema(
                requested=len(scrape_request.usernames),
                failed=len(scrape_request.usernames),
            ),
            error=error,
        )
        return build_batch_scrape_summary(
            original_request,
            scrape_request,
            response=failed_response,
        )

    def _build_scraper_backend(self) -> ApifyInstagramScraperBackend:
        if not settings.APIFY_API_TOKEN:
            raise RuntimeError("APIFY_API_TOKEN is not configured.")

        return ApifyInstagramScraperBackend(
            api_token=settings.APIFY_API_TOKEN,
            include_about_section=False,
        )

    async def _complete_job(
        self,
        *,
        job_id: str,
        attempt: int,
        status: TerminalJobStatus,
        summary: InstagramBatchScrapeSummaryResponse,
        error: str | None,
    ) -> bool:
        with Session(engine) as session:
            job_service = InstagramJobService(
                session=session,
                jobs_collection=SqlJobProjectionRepository(session=session),
                job_control_repositories={
                    "apify": self._repository,
                    "worker": get_instagram_job_control_repository(),
                },
                user_events_repository=get_instagram_user_events_repository(),
            )
            await job_service.complete_job(
                job_id=job_id,
                payload=InstagramScrapeJobTerminalizationRequest(
                    status=status,
                    attempt=attempt,
                    worker_id=self._worker_id,
                    completed_at=datetime.now(UTC),
                    summary=summary,
                    error=error,
                ),
            )
        return True


__all__ = ["ApifyInstagramJobRunner"]
