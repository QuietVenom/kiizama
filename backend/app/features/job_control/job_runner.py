"""Consume queued jobs inside the backend, for any platform."""

from __future__ import annotations

import asyncio
import logging
from abc import ABC, abstractmethod
from contextlib import suppress
from typing import Any, Literal, Protocol

from kiizama_core.job_control import (
    JobControlUnavailableError,
    JobRuntimeHandle,
    JobWorkerRuntime,
)
from kiizama_core.job_control.schemas import QueuedJobMessage
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError

logger = logging.getLogger(__name__)

TerminalJobStatus = Literal["done", "failed"]
_MAX_BACKOFF_SECONDS = 30.0
_MAX_ERROR_LENGTH = 1000


class JobCounters(Protocol):
    @property
    def failed(self) -> int: ...


class JobSummary(Protocol):
    @property
    def counters(self) -> JobCounters: ...

    @property
    def error(self) -> str | None: ...


def _is_dependency_error(exc: Exception) -> bool:
    return isinstance(exc, JobControlUnavailableError | SQLAlchemyError | RedisError)


class BackgroundJobRunner[SummaryT: JobSummary](ABC):
    """Poll, execute, retry and complete jobs with bounded concurrency.

    Each platform defines how a job is executed and how it is completed.
    """

    def __init__(
        self,
        *,
        name: str,
        runtime: JobWorkerRuntime,
        max_concurrent_jobs: int,
    ) -> None:
        self._name = name
        self._runtime = runtime
        self._stop_event = asyncio.Event()
        self._semaphore = asyncio.Semaphore(max_concurrent_jobs)
        self._loop_task: asyncio.Task[None] | None = None
        self._job_tasks: set[asyncio.Task[None]] = set()

    @property
    @abstractmethod
    def _poll_seconds(self) -> float: ...

    @property
    @abstractmethod
    def _max_attempts(self) -> int: ...

    @abstractmethod
    async def _run_job(self, handle: JobRuntimeHandle) -> tuple[SummaryT, str | None]:
        """Execute the job and return its summary and error."""

    @abstractmethod
    async def _build_terminal_failure_summary(
        self, payload: dict[str, Any], *, error: str
    ) -> SummaryT:
        """Describe the outcome of a job that has no attempts left."""

    @abstractmethod
    async def _complete_job(
        self,
        *,
        job_id: str,
        attempt: int,
        status: TerminalJobStatus,
        summary: SummaryT,
        error: str | None,
    ) -> bool:
        """Store the final result and return whether the message can be removed."""

    def _is_internal_job(self, payload: dict[str, Any]) -> bool:
        """Return whether the job has no owner to notify or charge."""
        del payload
        return False

    async def start(self) -> None:
        if self._loop_task is not None:
            return
        await self._runtime.ensure_consumer_group()
        self._loop_task = asyncio.create_task(self._run_loop())
        await asyncio.sleep(0)
        if self._loop_task.done():
            self._loop_task.result()
        logger.info("%s job runner started.", self._name)

    @property
    def is_running(self) -> bool:
        return self._loop_task is not None and not self._loop_task.done()

    async def stop(self) -> None:
        self._stop_event.set()
        if self._loop_task is not None:
            self._loop_task.cancel()
            with suppress(asyncio.CancelledError):
                await self._loop_task
        if self._job_tasks:
            for task in self._job_tasks:
                task.cancel()
            await asyncio.gather(*self._job_tasks, return_exceptions=True)
        logger.info("%s job runner stopped.", self._name)

    async def _run_loop(self) -> None:
        backoff_seconds = self._poll_seconds
        while not self._stop_event.is_set():
            await self._semaphore.acquire()
            if self._stop_event.is_set():
                self._semaphore.release()
                return

            try:
                messages = await self._runtime.poll_messages()
            except asyncio.CancelledError:
                self._semaphore.release()
                raise
            except Exception as exc:
                self._semaphore.release()
                if _is_dependency_error(exc):
                    logger.warning(
                        "%s job runner waiting on dependencies: %s", self._name, exc
                    )
                    await asyncio.sleep(backoff_seconds)
                    backoff_seconds = min(backoff_seconds * 2, _MAX_BACKOFF_SECONDS)
                    continue
                logger.exception(
                    "%s job runner failed to poll jobs: %s", self._name, exc
                )
                await asyncio.sleep(self._poll_seconds)
                continue

            backoff_seconds = self._poll_seconds
            if not messages:
                self._semaphore.release()
                continue

            task = asyncio.create_task(self._process_message(messages[0]))
            self._job_tasks.add(task)
            task.add_done_callback(self._finalize_job_task)

    def _finalize_job_task(self, task: asyncio.Task[None]) -> None:
        self._job_tasks.discard(task)
        self._semaphore.release()

    async def _process_message(self, message: QueuedJobMessage) -> None:
        handle = await self._runtime.start_job(message)
        if handle is None:
            return

        ack = False
        expire_state = False
        payload = handle.message.payload
        status: TerminalJobStatus = "done"
        error: str | None
        try:
            if handle.attempt > self._max_attempts:
                summary = await self._build_terminal_failure_summary(
                    payload,
                    error="Max attempts reached before successful completion.",
                )
                status = "failed" if summary.counters.failed > 0 else "done"
                error = summary.error
            else:
                try:
                    summary, error = await self._run_job(handle)
                except Exception as exc:
                    logger.exception(
                        "%s job %s failed on attempt %s/%s: %s",
                        self._name,
                        handle.job_id,
                        handle.attempt,
                        self._max_attempts,
                        exc,
                    )
                    if handle.attempt < self._max_attempts:
                        return
                    error = str(exc)[:_MAX_ERROR_LENGTH]
                    summary = await self._build_terminal_failure_summary(
                        payload, error=error
                    )
                    status = "failed" if summary.counters.failed > 0 else "done"

            if handle.lease_lost.is_set():
                logger.warning(
                    "Skipping %s job finalization for %s because lease was lost.",
                    self._name,
                    handle.job_id,
                )
                return

            if self._is_internal_job(payload):
                ack = True
                expire_state = True
            else:
                ack = await self._complete_job(
                    job_id=handle.job_id,
                    attempt=handle.attempt,
                    status=status,
                    summary=summary,
                    error=error,
                )
        finally:
            await self._runtime.finish_job(handle, ack=ack, expire_state=expire_state)


__all__ = ["BackgroundJobRunner", "TerminalJobStatus"]
