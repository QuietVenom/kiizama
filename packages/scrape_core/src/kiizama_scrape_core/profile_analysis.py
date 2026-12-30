"""Classify creator profiles with OpenAI, for any platform.

Each platform provides its own prompt, response format and profile data.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol

from openai import OpenAI
from openai.types.responses.response_text_config_param import ResponseTextConfigParam
from openai.types.shared_params import Reasoning

ANALYSIS_MODEL = "gpt-6-luna"
# The model reasons by default, which is slower and unnecessary for closed labels.
ANALYSIS_REASONING: Reasoning = {"effort": "none"}
ANALYSIS_TIMEOUT_SECONDS = 60.0
ANALYSIS_MAX_RETRIES = 1


class AnalyzedProfile(Protocol):
    ai_categories: list[str]
    ai_roles: list[str]
    ai_error: str | None


@dataclass(slots=True)
class ProfileAnalysisResult:
    username: str
    categories: list[str] = field(default_factory=list)
    roles: list[str] = field(default_factory=list)


def deserialize_profile_analysis_response(raw: Any) -> list[ProfileAnalysisResult]:
    results_raw = raw.get("results") if isinstance(raw, dict) else raw
    if not isinstance(results_raw, list):
        raise TypeError("Unsupported response type for deserialization")
    return [
        ProfileAnalysisResult(
            username=str(item.get("username", "")),
            categories=[
                str(value) for value in item.get("categories", []) if value is not None
            ],
            roles=[str(value) for value in item.get("roles", []) if value is not None],
        )
        for item in results_raw
        if isinstance(item, dict)
    ]


class OpenAIProfileAnalyzer:
    def __init__(
        self,
        *,
        system_prompt: str,
        text_config: ResponseTextConfigParam,
        api_key: str | None = None,
        model: str = ANALYSIS_MODEL,
        client_factory: Callable[..., OpenAI] = OpenAI,
        logger: logging.Logger | None = None,
    ) -> None:
        self._system_prompt = system_prompt
        self._text_config = text_config
        self._api_key = api_key
        self._model = model
        self._client_factory = client_factory
        self._client: OpenAI | None = None
        self._logger = logger or logging.getLogger(__name__)

    async def analyze(
        self,
        results: Mapping[str, AnalyzedProfile],
        payloads: Mapping[str, dict[str, Any]],
    ) -> None:
        """Write the categories and roles of each payload into its result.

        Both mappings share their keys, and each payload includes its "username".
        A failed analysis is recorded in the results instead of being raised.
        """
        if not payloads:
            return

        try:
            prompt = json.dumps(list(payloads.values()), ensure_ascii=False)
            raw = json.loads(await asyncio.to_thread(self._request, prompt))
            # The model answers with the username it received, so match on that value.
            analyses = {
                analysis.username.lower(): analysis
                for analysis in deserialize_profile_analysis_response(raw)
            }
            for key, payload in payloads.items():
                analysis = analyses.get(payload["username"].lower())
                if analysis is None:
                    self._logger.warning("AI analysis omitted one profile.")
                    results[key].ai_error = "AI response missing for this profile"
                    continue
                results[key].ai_categories = analysis.categories
                results[key].ai_roles = analysis.roles
        except Exception as exc:  # pragma: no cover - resilience for AI call
            self._logger.warning("AI analysis failed for batch: %s", exc)
            for key in payloads:
                results[key].ai_error = str(exc)

    def _request(self, prompt: str) -> str:
        response = self._get_client().responses.create(
            model=self._model,
            input=[
                {"role": "system", "content": self._system_prompt},
                {"role": "user", "content": prompt},
            ],
            text=self._text_config,
            reasoning=ANALYSIS_REASONING,
        )
        return response.output_text

    def _get_client(self) -> OpenAI:
        if self._client is None:
            api_key = self._api_key or os.getenv("OPENAI_API_KEY")
            if not api_key:
                raise ValueError("OPENAI_API_KEY is required for profile analysis.")
            self._client = self._client_factory(
                api_key=api_key,
                timeout=ANALYSIS_TIMEOUT_SECONDS,
                max_retries=ANALYSIS_MAX_RETRIES,
            )
        return self._client


__all__ = [
    "ANALYSIS_MAX_RETRIES",
    "ANALYSIS_MODEL",
    "ANALYSIS_REASONING",
    "ANALYSIS_TIMEOUT_SECONDS",
    "AnalyzedProfile",
    "OpenAIProfileAnalyzer",
    "ProfileAnalysisResult",
    "deserialize_profile_analysis_response",
]
