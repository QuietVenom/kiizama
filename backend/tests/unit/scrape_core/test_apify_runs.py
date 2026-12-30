from __future__ import annotations

import logging
from types import SimpleNamespace
from typing import Any, cast

import pytest
from kiizama_scrape_core.apify_runs import (
    normalize_usernames,
    resolve_usernames,
    run_actor,
)

logger = logging.getLogger(__name__)


class FakeApifyClient:
    """Return the items configured for each actor and record what it received."""

    def __init__(self, items_by_actor: dict[str, list[Any]]) -> None:
        self.items_by_actor = items_by_actor
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def actor(self, actor_id: str) -> Any:
        async def call(*, run_input: dict[str, Any], **_: Any) -> dict[str, Any]:
            self.calls.append((actor_id, run_input))
            return {"id": "run", "status": "SUCCEEDED", "defaultDatasetId": actor_id}

        return SimpleNamespace(call=call)

    def dataset(self, dataset_id: str) -> Any:
        async def list_items() -> Any:
            return SimpleNamespace(items=self.items_by_actor[dataset_id])

        return SimpleNamespace(list_items=list_items)


@pytest.mark.anyio
async def test_backup_actor_receives_only_the_usernames_the_main_one_missed() -> None:
    client = FakeApifyClient(
        {
            "main": [{"name": "alpha", "followers": 1}],
            "backup": [{"authorName": "beta", "fans": 2}, "not an item"],
        }
    )

    async def main(usernames: list[str]) -> dict[str, int]:
        items = await run_actor(
            cast(Any, client),
            actor_id="main",
            run_input={"profiles": usernames},
            logger=logger,
        )
        return {item["name"]: item["followers"] for item in items}

    async def backup(usernames: list[str]) -> dict[str, int]:
        items = await run_actor(
            cast(Any, client),
            actor_id="backup",
            run_input={"handles": usernames},
            logger=logger,
        )
        return {item["authorName"]: item["fans"] for item in items}

    resolved, error = await resolve_usernames(
        ["alpha", "beta", "gamma"],
        attempts=[main, backup],
        unresolved_error="not retrieved",
        logger=logger,
    )

    assert client.calls == [
        ("main", {"profiles": ["alpha", "beta", "gamma"]}),
        ("backup", {"handles": ["beta", "gamma"]}),
    ]
    assert resolved == {"alpha": 1, "beta": 2}
    assert error == "not retrieved"


def test_normalize_usernames_cleans_deduplicates_and_limits_the_batch() -> None:
    raw = [" @Alpha ", "alpha", "", None, *[f"creator{index}" for index in range(12)]]

    usernames = normalize_usernames(raw)

    assert usernames == ["alpha", *[f"creator{index}" for index in range(9)]]
