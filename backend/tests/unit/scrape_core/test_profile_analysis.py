from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any, cast

import pytest
from kiizama_scrape_core.profile_analysis import OpenAIProfileAnalyzer


@pytest.mark.anyio
async def test_each_platform_sends_its_own_prompt_format_and_data() -> None:
    requests: list[dict[str, Any]] = []

    def create(**kwargs: Any) -> Any:
        requests.append(kwargs)
        output = {
            "results": [
                {"username": "Alpha", "categories": ["Travel"], "roles": ["Educator"]}
            ]
        }
        return SimpleNamespace(output_text=json.dumps(output))

    analyzer = OpenAIProfileAnalyzer(
        system_prompt="Classify these TikTok creators.",
        text_config={"format": {"type": "text"}},
        api_key="test-key",
        client_factory=cast(
            Any, lambda **_: SimpleNamespace(responses=SimpleNamespace(create=create))
        ),
    )
    result = SimpleNamespace(ai_categories=[], ai_roles=[], ai_error=None)
    payload = {"username": "alpha", "videos": [{"plays": 10}]}

    await analyzer.analyze({"alpha": result}, {"alpha": payload})

    assert requests[0]["text"] == {"format": {"type": "text"}}
    assert requests[0]["input"][0]["content"] == "Classify these TikTok creators."
    assert json.loads(requests[0]["input"][1]["content"]) == [payload]
    assert result.ai_categories == ["Travel"]
    assert result.ai_roles == ["Educator"]
    assert result.ai_error is None
