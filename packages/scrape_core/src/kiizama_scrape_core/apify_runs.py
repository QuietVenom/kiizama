"""Run Apify actors and resolve batches of usernames, for any platform."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable, Iterable, Sequence
from typing import Any

from apify_client import ApifyClientAsync
from apify_client.errors import ApifyApiError

APIFY_MAX_USERNAMES = 10
APIFY_RUN_TIMEOUT_SECONDS = 120
# Slightly longer than the run, in case Apify never reports a final status.
APIFY_RUN_WAIT_SECONDS = 150
_FINAL_STATUSES = frozenset({"SUCCEEDED", "FAILED", "TIMED-OUT", "ABORTED"})
_TEMPORARY_CLIENT_ERRORS = frozenset({408, 429})


def normalize_usernames(usernames: Iterable[Any]) -> list[str]:
    """Clean and deduplicate usernames, up to the maximum allowed per run."""
    normalized: list[str] = []
    for raw_username in usernames:
        if not isinstance(raw_username, str):
            continue

        username = raw_username.strip().removeprefix("@").lower()
        if not username or username in normalized:
            continue

        normalized.append(username)
        if len(normalized) >= APIFY_MAX_USERNAMES:
            break

    return normalized


async def run_actor(
    client: ApifyClientAsync,
    *,
    actor_id: str,
    run_input: dict[str, Any],
    logger: logging.Logger,
) -> list[dict[str, Any]]:
    """Run an actor once and return the items it produced, even if incomplete."""
    run = await client.actor(actor_id).call(
        run_input=run_input,
        timeout_secs=APIFY_RUN_TIMEOUT_SECONDS,
        wait_secs=APIFY_RUN_WAIT_SECONDS,
    )
    if run is None:
        raise RuntimeError("Actor run failed.")

    status = run.get("status")
    if status != "SUCCEEDED":
        logger.warning("Apify run ended with status %s.", status)
    if status not in _FINAL_STATUSES:
        await _abort_run(client, run.get("id"), logger=logger)

    dataset_id = run.get("defaultDatasetId")
    if not dataset_id:
        raise RuntimeError("Actor run did not return a default dataset id.")

    page = await client.dataset(dataset_id).list_items()
    return [item for item in page.items if isinstance(item, dict)]


async def resolve_usernames[ResultT](
    usernames: Sequence[str],
    *,
    attempts: Sequence[Callable[[list[str]], Awaitable[dict[str, ResultT]]]],
    unresolved_error: str,
    logger: logging.Logger,
) -> tuple[dict[str, ResultT], str]:
    """Resolve usernames, asking each attempt only for the ones still missing.

    Each attempt returns only the usernames with a definitive outcome. The second
    value explains why the remaining ones are unresolved. An attempt that Apify
    rejects permanently is not repeated, but a different one still runs.
    """
    resolved: dict[str, ResultT] = {}
    pending = list(usernames)
    error = unresolved_error
    rejected: list[Callable[[list[str]], Awaitable[dict[str, ResultT]]]] = []

    for number, attempt in enumerate(attempts, start=1):
        if attempt in rejected:
            continue
        if number > 1:
            logger.warning(
                "Launching another Apify run for %s unresolved usernames.",
                len(pending),
            )
        try:
            resolved.update(await attempt(pending))
        except Exception as exc:
            logger.exception("Apify profile scrape failed: %s", exc)
            error = str(exc) or unresolved_error
            if _is_permanent_error(exc):
                rejected.append(attempt)
        else:
            error = unresolved_error

        pending = [name for name in usernames if name not in resolved]
        if not pending:
            break

    if pending:
        logger.warning(
            "Apify left %s of %s usernames unresolved.", len(pending), len(usernames)
        )
    return resolved, error


async def _abort_run(
    client: ApifyClientAsync, run_id: str | None, *, logger: logging.Logger
) -> None:
    if not run_id:
        return
    try:
        await client.run(run_id).abort()
    except Exception as exc:
        logger.warning("Could not abort the Apify run: %s", exc)


def _is_permanent_error(exc: Exception) -> bool:
    """Return whether repeating the request would fail for the same reason."""
    return (
        isinstance(exc, ApifyApiError)
        and 400 <= exc.status_code < 500
        and exc.status_code not in _TEMPORARY_CLIENT_ERRORS
    )


__all__ = [
    "APIFY_MAX_USERNAMES",
    "APIFY_RUN_TIMEOUT_SECONDS",
    "APIFY_RUN_WAIT_SECONDS",
    "normalize_usernames",
    "resolve_usernames",
    "run_actor",
]
