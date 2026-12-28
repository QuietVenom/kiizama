from __future__ import annotations

from types import SimpleNamespace
from typing import Any, cast

import pytest
from apify_client.errors import ApifyApiError
from kiizama_scrape_core.ig_scraper_v2 import apify as apify_module
from kiizama_scrape_core.ig_scraper_v2.apify import (
    UNRESOLVED_ERROR,
    ApifyInstagramProfileScraper,
    ApifyInstagramScraperBackend,
)
from kiizama_scrape_core.ig_scraper_v2.schemas import (
    InstagramBatchScrapeRequest,
    InstagramBatchScrapeResponse,
)
from kiizama_scrape_core.ig_scraper_v2.service import NOT_FOUND_ERROR

ALL_USERNAMES = [f"creator{index}" for index in range(10)]


def _profile_item(username: str, *, likes: list[int] | None = None) -> dict[str, Any]:
    return {
        "id": f"id-{username}",
        "username": username,
        "followersCount": 1000,
        "latestPosts": [
            {"shortCode": f"POST{index}", "likesCount": count, "commentsCount": 5}
            for index, count in enumerate(likes or [10])
        ],
    }


def _not_found_item(username: str) -> dict[str, Any]:
    return {
        "url": f"https://www.instagram.com/{username}",
        "username": username,
        "error": "not_found",
        "errorDescription": "Profile does not exist",
    }


def _api_error(status_code: int) -> ApifyApiError:
    response = SimpleNamespace(
        text="",
        status_code=status_code,
        json=lambda: {"error": {"message": f"HTTP {status_code}", "type": "error"}},
    )
    return ApifyApiError(cast(Any, response), attempt=1)


class FakeApifyClient:
    """Replay one (status, items) pair or exception per Apify run."""

    def __init__(self, *runs: tuple[str, list[dict[str, Any]]] | Exception) -> None:
        self.runs = runs
        self.calls: list[dict[str, Any]] = []
        self.aborted: list[str] = []
        self.abort_error: Exception | None = None

    def actor(self, actor_id: str) -> Any:
        del actor_id
        return SimpleNamespace(call=self._call)

    def dataset(self, dataset_id: str) -> Any:
        return SimpleNamespace(list_items=lambda: self._list_items(int(dataset_id)))

    def run(self, run_id: str) -> Any:
        return SimpleNamespace(abort=lambda: self._abort(run_id))

    async def _call(self, **kwargs: Any) -> dict[str, Any]:
        index = len(self.calls)
        self.calls.append(kwargs)
        run = self.runs[index]
        if isinstance(run, Exception):
            raise run
        return {
            "id": f"run-{index}",
            "status": run[0],
            "defaultDatasetId": str(index),
        }

    async def _list_items(self, index: int) -> Any:
        run = self.runs[index]
        assert not isinstance(run, Exception)
        return SimpleNamespace(items=run[1])

    async def _abort(self, run_id: str) -> None:
        self.aborted.append(run_id)
        if self.abort_error:
            raise self.abort_error

    @property
    def requested_usernames(self) -> list[list[str]]:
        return [call["run_input"]["usernames"] for call in self.calls]


async def _scrape(client: FakeApifyClient, usernames: list[str]) -> dict[str, Any]:
    scraper = ApifyInstagramProfileScraper(api_token="test-token", usernames=usernames)
    scraper._client = cast(Any, client)
    return await scraper.run()


def _successful(response: dict[str, Any]) -> list[str]:
    return [name for name, result in response["results"].items() if result["success"]]


@pytest.mark.anyio
async def test_complete_batch_uses_a_single_bounded_run() -> None:
    client = FakeApifyClient(
        ("SUCCEEDED", [_profile_item(name) for name in ALL_USERNAMES])
    )

    response = await _scrape(client, ALL_USERNAMES)

    assert _successful(response) == ALL_USERNAMES
    assert response["error"] is None
    assert len(client.calls) == 1
    assert client.calls[0]["timeout_secs"] == 120
    assert client.calls[0]["wait_secs"] == 150
    assert client.aborted == []


@pytest.mark.anyio
@pytest.mark.parametrize("status", ["TIMED-OUT", "SUCCEEDED", "FAILED"])
async def test_second_run_recovers_only_the_missing_usernames(status: str) -> None:
    client = FakeApifyClient(
        (status, [_profile_item(name) for name in ALL_USERNAMES[:8]]),
        ("SUCCEEDED", [_profile_item(name) for name in ALL_USERNAMES[8:]]),
    )

    response = await _scrape(client, ALL_USERNAMES)

    assert client.requested_usernames == [ALL_USERNAMES, ALL_USERNAMES[8:]]
    assert _successful(response) == ALL_USERNAMES
    assert response["counters"] == {
        "requested": 10,
        "successful": 10,
        "failed": 0,
        "not_found": 0,
    }


@pytest.mark.anyio
@pytest.mark.parametrize(
    "second_run", [("SUCCEEDED", []), RuntimeError("network down")]
)
async def test_still_missing_usernames_fail_and_keep_the_rest(second_run: Any) -> None:
    client = FakeApifyClient(
        ("TIMED-OUT", [_profile_item(name) for name in ALL_USERNAMES[:8]]),
        second_run,
    )

    response = await _scrape(client, ALL_USERNAMES)

    assert len(client.calls) == 2
    assert _successful(response) == ALL_USERNAMES[:8]
    # A batch error would discard the 8 profiles before saving them.
    assert response["error"] is None
    assert response["counters"] == {
        "requested": 10,
        "successful": 8,
        "failed": 2,
        "not_found": 0,
    }


@pytest.mark.anyio
async def test_only_explicit_not_found_items_are_nonexistent() -> None:
    client = FakeApifyClient(
        (
            "SUCCEEDED",
            [
                _profile_item("alpha"),
                _not_found_item("ghost"),
                {"username": "blocked", "error": "restricted_page"},
                {"username": "empty", "id": None},
                {"username": "invalid", "id": "1", "followersCount": "many"},
            ],
        ),
        ("SUCCEEDED", []),
    )
    usernames = ["alpha", "ghost", "blocked", "empty", "invalid"]

    response = await _scrape(client, usernames)

    assert client.requested_usernames[1] == ["blocked", "empty", "invalid"]
    assert response["results"]["ghost"]["error"] == NOT_FOUND_ERROR
    for username in ("blocked", "empty", "invalid"):
        assert response["results"][username]["error"] == UNRESOLVED_ERROR
    assert response["counters"] == {
        "requested": 5,
        "successful": 1,
        "failed": 3,
        "not_found": 1,
    }


@pytest.mark.anyio
@pytest.mark.parametrize("status_code", [400, 401, 402])
async def test_permanent_errors_are_not_retried(status_code: int) -> None:
    client = FakeApifyClient(_api_error(status_code))

    response = await _scrape(client, ["alpha", "beta"])

    assert len(client.calls) == 1
    assert response["error"] == f"HTTP {status_code}"
    assert response["counters"]["failed"] == 2


@pytest.mark.anyio
@pytest.mark.parametrize("status_code", [408, 429, 503])
async def test_temporary_errors_allow_the_second_run(status_code: int) -> None:
    client = FakeApifyClient(
        _api_error(status_code), ("SUCCEEDED", [_profile_item("alpha")])
    )

    response = await _scrape(client, ["alpha"])

    assert _successful(response) == ["alpha"]
    assert response["error"] is None


@pytest.mark.anyio
@pytest.mark.parametrize("abort_error", [None, RuntimeError("abort failed")])
async def test_run_without_final_status_is_aborted_and_its_items_are_kept(
    abort_error: Exception | None,
) -> None:
    client = FakeApifyClient(
        ("RUNNING", [_profile_item("alpha")]),
        ("SUCCEEDED", [_profile_item("beta")]),
    )
    client.abort_error = abort_error

    response = await _scrape(client, ["alpha", "beta"])

    assert client.aborted == ["run-0"]
    assert _successful(response) == ["alpha", "beta"]


@pytest.mark.anyio
async def test_negative_likes_are_hidden_and_zero_likes_are_kept() -> None:
    client = FakeApifyClient(("SUCCEEDED", [_profile_item("alpha", likes=[-1, 0, 30])]))

    result = (await _scrape(client, ["alpha"]))["results"]["alpha"]

    assert [post["like_count"] for post in result["posts"]] == [None, 0, 30]
    assert [post["comment_count"] for post in result["posts"]] == [5, 5, 5]
    assert result["metrics"]["post_metrics"]["avg_likes"] == 15


@pytest.mark.anyio
async def test_scraper_backend_adapts_request_to_profile_scraper(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    class FakeProfileScraper:
        def __init__(self, **kwargs: Any) -> None:
            captured.update(kwargs)

        async def run(self) -> dict[str, Any]:
            return {
                "results": {
                    "alpha": {
                        "success": True,
                        "error": None,
                    }
                },
                "counters": {
                    "requested": 1,
                    "successful": 1,
                    "failed": 0,
                    "not_found": 0,
                },
                "error": None,
            }

    monkeypatch.setattr(
        apify_module, "ApifyInstagramProfileScraper", FakeProfileScraper
    )

    backend = ApifyInstagramScraperBackend(
        api_token="test-token",
        include_about_section=True,
    )
    response = await backend.scrape(InstagramBatchScrapeRequest(usernames=["alpha"]))

    assert isinstance(response, InstagramBatchScrapeResponse)
    assert response.results["alpha"].success is True
    assert response.counters.successful == 1
    assert captured == {
        "api_token": "test-token",
        "usernames": ["alpha"],
        "actor_id": apify_module.APIFY_INSTAGRAM_PROFILE_SCRAPER_ACTOR_ID,
        "include_about_section": True,
    }
