"""Rules shared by every platform to process a batch of usernames."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any, Literal, NamedTuple, Protocol

UsernameStatus = Literal["success", "failed", "skipped", "not_found"]


class ProfileOutcome(Protocol):
    @property
    def success(self) -> bool: ...

    @property
    def error(self) -> str | None: ...


class UsernameOutcome(NamedTuple):
    username: str
    status: UsernameStatus
    error: str | None = None


def select_usernames_to_refresh(
    usernames: Sequence[str],
    stored_profiles: Iterable[Mapping[str, Any]],
    *,
    should_refresh: Callable[[Mapping[str, Any] | None], bool],
) -> list[str]:
    """Return the usernames without a stored profile that is still current."""
    stored_by_username = {
        str(profile.get("username", "")).lower(): profile
        for profile in stored_profiles
        if profile.get("username")
    }
    return [
        username
        for username in usernames
        if should_refresh(stored_by_username.get(username))
    ]


def resolve_username_outcomes(
    requested: Sequence[str],
    scraped: Iterable[str],
    results: Mapping[str, ProfileOutcome],
    *,
    not_found_error: str,
) -> list[UsernameOutcome]:
    """Describe what happened with each requested username, in the same order."""
    scraped_usernames = set(scraped)
    outcomes: list[UsernameOutcome] = []
    for username in requested:
        result = results.get(username)
        if username not in scraped_usernames:
            outcomes.append(UsernameOutcome(username, "skipped"))
        elif result is None:
            outcomes.append(UsernameOutcome(username, "failed"))
        elif result.success:
            outcomes.append(UsernameOutcome(username, "success"))
        elif result.error == not_found_error:
            outcomes.append(UsernameOutcome(username, "not_found", result.error))
        else:
            outcomes.append(UsernameOutcome(username, "failed", result.error))
    return outcomes


__all__ = [
    "UsernameOutcome",
    "UsernameStatus",
    "resolve_username_outcomes",
    "select_usernames_to_refresh",
]
