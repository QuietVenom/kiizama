from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from kiizama_scrape_core.ig_scraper_v2 import (
    ApifyInstagramScraperBackend,
    execute_scrape_job_payload_result,
)
from kiizama_scrape_core.ig_scraper_v2 import apify as apify_module
from kiizama_scrape_core.ig_scraper_v2.schemas import InstagramBatchScrapeResponse
from sqlmodel import Session, col, delete, select

from app import crud_users as crud
from app.core.db import engine
from app.features.billing import FEATURE_ENDPOINT_KEYS, reserve_feature_usage
from app.features.billing.models import UsageReservation, UserAccessOverride
from app.features.ig_scraper_jobs.billing import (
    IG_SCRAPER_BILLING_FEATURE_CODE,
    finalize_instagram_job_billing,
)
from app.models import (
    IgMetrics,
    IgPostsDocument,
    IgProfile,
    IgProfileSnapshot,
    IgReelsDocument,
    UserCreate,
)
from tests.utils.utils import random_email, random_password

USERNAMES = [f"partial_creator_{index}" for index in range(10)]


class _TimedOutApifyClient:
    """Return 8 of 10 profiles in the first run and nothing in the second."""

    calls = 0

    def __init__(self, token: str) -> None:
        del token

    def actor(self, actor_id: str) -> Any:
        del actor_id
        return SimpleNamespace(call=self._call)

    def dataset(self, dataset_id: str) -> Any:
        return SimpleNamespace(list_items=lambda: self._list_items(dataset_id))

    async def _call(self, **kwargs: Any) -> dict[str, Any]:
        del kwargs
        type(self).calls += 1
        return {
            "id": "run",
            "status": "TIMED-OUT",
            "defaultDatasetId": str(self.calls),
        }

    async def _list_items(self, dataset_id: str) -> Any:
        found = USERNAMES[:8] if dataset_id == "1" else []
        return SimpleNamespace(
            items=[
                {
                    "id": f"id-{username}",
                    "username": username,
                    "profilePicUrl": "https://cdn.example.test/profile.jpg",
                }
                for username in found
            ]
        )


class _FailedAnalysisService:
    async def enrich_scrape_response(
        self, response: InstagramBatchScrapeResponse
    ) -> InstagramBatchScrapeResponse:
        for result in response.results.values():
            result.ai_error = "analysis failed"
        return response


@pytest.fixture(autouse=True)
def clear_instagram_tables(db: Session) -> Any:
    yield
    for model in (
        IgProfileSnapshot,
        IgPostsDocument,
        IgReelsDocument,
        IgMetrics,
        IgProfile,
    ):
        db.exec(delete(model))
    db.commit()


def test_partial_batch_saves_and_charges_only_the_retrieved_profiles(
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(apify_module, "ApifyClientAsync", _TimedOutApifyClient)
    user = crud.create_user(
        session=db,
        user_create=UserCreate(email=random_email(), password=random_password()),
    )
    db.add(
        UserAccessOverride(
            user_id=user.id,
            code="ambassador",
            is_unlimited=True,
            starts_at=datetime.now(UTC) - timedelta(minutes=1),
        )
    )
    db.commit()
    job_id = f"job-{uuid.uuid4()}"
    reserve_feature_usage(
        session=db,
        user_id=user.id,
        feature_code=IG_SCRAPER_BILLING_FEATURE_CODE,
        endpoint_key=FEATURE_ENDPOINT_KEYS["ig_scraper_apify"],
        max_units_requested=len(USERNAMES),
        request_key=job_id,
        job_id=job_id,
    )

    async def run_job() -> Any:
        result = await execute_scrape_job_payload_result(
            {"usernames": USERNAMES},
            session_factory=lambda: Session(engine),
            scraper_backend=ApifyInstagramScraperBackend(api_token="test-token"),
            analysis_service=_FailedAnalysisService(),
        )
        await finalize_instagram_job_billing(
            session=db,
            owner_user_id=user.id,
            job_id=job_id,
            execution_mode="apify",
            job_status="done",
            summary=result.summary,
        )
        return result

    result = asyncio.run(run_job())

    statuses = {item.username: item.status for item in result.summary.usernames}
    assert statuses == {
        username: "success" if username in USERNAMES[:8] else "failed"
        for username in USERNAMES
    }
    assert result.error is None
    assert _TimedOutApifyClient.calls == 2

    db.expire_all()
    saved = db.exec(
        select(IgProfile.username).where(col(IgProfile.username).in_(USERNAMES))
    ).all()
    assert sorted(saved) == USERNAMES[:8]

    reservation = db.exec(
        select(UsageReservation).where(UsageReservation.job_id == job_id)
    ).one()
    assert reservation.reserved_count == 10
    assert reservation.consumed_count == 8
