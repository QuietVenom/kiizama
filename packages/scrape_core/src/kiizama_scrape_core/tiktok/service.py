from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

NOT_FOUND_ERROR = "TikTok username does not exist"
UNRESOLVED_ERROR = "TikTok profile could not be retrieved"
PROFILE_LIFETIME = timedelta(hours=24)


def should_refresh_profile(
    stored_profile: Mapping[str, Any] | None, *, now: datetime | None = None
) -> bool:
    """Return whether 24 hours have passed since the last successful retrieval."""
    if stored_profile is None:
        return True
    updated_at: datetime = stored_profile["updated_at"]
    return (now or datetime.now(UTC)) - updated_at >= PROFILE_LIFETIME


__all__ = [
    "NOT_FOUND_ERROR",
    "PROFILE_LIFETIME",
    "UNRESOLVED_ERROR",
    "should_refresh_profile",
]
