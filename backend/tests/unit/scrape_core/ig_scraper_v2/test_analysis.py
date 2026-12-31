from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest
from kiizama_scrape_core.ig_scraper_v2 import analysis as analysis_module
from kiizama_scrape_core.ig_scraper_v2.analysis import (
    OpenAIInstagramProfileAnalysisServiceV2,
)
from kiizama_scrape_core.ig_scraper_v2.schemas import (
    InstagramBatchProfileResult,
    InstagramBatchScrapeResponse,
    InstagramProfileSchema,
)


class FakeOpenAI:
    client_kwargs: dict[str, Any] = {}
    request: dict[str, Any] = {}
    output: str | Exception = ""

    def __init__(self, **kwargs: Any) -> None:
        FakeOpenAI.client_kwargs = kwargs
        self.responses = SimpleNamespace(create=self._create)

    def _create(self, **kwargs: Any) -> Any:
        FakeOpenAI.request = kwargs
        if isinstance(FakeOpenAI.output, Exception):
            raise FakeOpenAI.output
        return SimpleNamespace(output_text=FakeOpenAI.output)


@pytest.fixture(autouse=True)
def fake_openai(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(analysis_module, "OpenAI", FakeOpenAI)


async def _enrich(
    usernames: list[str], output: str | Exception
) -> InstagramBatchScrapeResponse:
    FakeOpenAI.output = output
    service = OpenAIInstagramProfileAnalysisServiceV2(api_key="test-key")
    return await service.enrich_scrape_response(
        InstagramBatchScrapeResponse(
            results={
                name: InstagramBatchProfileResult(
                    user=InstagramProfileSchema(username=name), success=True
                )
                for name in usernames
            }
        )
    )


def _output(**categories: str) -> str:
    return json.dumps(
        {
            "results": [
                {"username": name, "categories": [category], "roles": ["Entertainment"]}
                for name, category in categories.items()
            ]
        }
    )


@pytest.mark.anyio
async def test_analysis_request_uses_bounded_model_without_reasoning() -> None:
    await _enrich(["alpha"], _output(alpha="Travel"))

    assert FakeOpenAI.request["model"] == "gpt-6-luna"
    assert FakeOpenAI.request["reasoning"] == {"effort": "none"}
    assert FakeOpenAI.client_kwargs["timeout"] == 60
    assert FakeOpenAI.client_kwargs["max_retries"] == 1


@pytest.mark.anyio
async def test_omitted_profile_does_not_shift_labels_to_another_profile() -> None:
    response = await _enrich(
        ["alpha", "beta", "gamma"], _output(Alpha="Travel", gamma="Fashion")
    )

    assert response.results["alpha"].ai_categories == ["Travel"]
    assert response.results["beta"].ai_categories == []
    assert response.results["beta"].ai_error
    assert response.results["gamma"].ai_categories == ["Fashion"]


@pytest.mark.anyio
async def test_failed_analysis_keeps_profiles_successful() -> None:
    response = await _enrich(["alpha"], TimeoutError("timed out"))

    assert response.error is None
    assert response.results["alpha"].success is True
    assert response.results["alpha"].ai_error == "timed out"
