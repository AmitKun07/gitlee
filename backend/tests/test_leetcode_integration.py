import os
from datetime import UTC, datetime
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest

from app.cache.keys import CacheKeys
from app.core.config import Settings
from app.integrations.base import (
    ProviderAuthenticationError,
    ProviderConnectionError,
    ProviderNotFoundError,
    ProviderRateLimitError,
    ProviderResponseError,
)
from app.integrations.leetcode import (
    LeetCodeClient,
    LeetCodeProfileAdapter,
    LeetCodeStatisticsAdapter,
    LeetCodeSubmissionAdapter,
)
from app.models.leetcode import LeetCodeProfile
from app.models.profile import DeveloperProfile
from app.models.sync_job import SyncJob
from app.repositories.activity import build_submission_dedup_key
from app.services.sync import SyncOrchestrationService
from app.tasks.jobs.sync import sync_leetcode_user_task


def _sample_profile_payload(
    *,
    username: str = "lee215",
    real_name: str | None = "lee",
    about_me: str | None = "Lee codes for fun",
    country: str | None = "China",
    github_url: str | None = "https://github.com/lee215",
    ranking: int | None = 96062,
) -> dict:
    return {
        "data": {
            "matchedUser": {
                "username": username,
                "githubUrl": github_url,
                "profile": {
                    "realName": real_name,
                    "userAvatar": "https://assets.leetcode.com/users/lee215/avatar.png",
                    "aboutMe": about_me,
                    "countryName": country,
                    "ranking": ranking,
                },
                "submitStats": {
                    "acSubmissionNum": [
                        {"difficulty": "All", "count": 719, "submissions": 2149},
                        {"difficulty": "Easy", "count": 129, "submissions": 388},
                        {"difficulty": "Medium", "count": 432, "submissions": 1259},
                        {"difficulty": "Hard", "count": 158, "submissions": 502},
                    ],
                    "totalSubmissionNum": [
                        {"difficulty": "All", "count": 784, "submissions": 4973},
                        {"difficulty": "Easy", "count": 136, "submissions": 820},
                        {"difficulty": "Medium", "count": 465, "submissions": 2801},
                        {"difficulty": "Hard", "count": 183, "submissions": 1352},
                    ],
                },
            }
        }
    }


async def test_leetcode_profile_and_statistics_full_and_optional_fields() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = request.read().decode("utf-8")
        if "minimal_user" in body:
            return httpx.Response(
                200,
                json=_sample_profile_payload(
                    username="minimal_user",
                    real_name=None,
                    about_me=None,
                    country=None,
                    github_url=None,
                    ranking=None,
                ),
            )
        return httpx.Response(200, json=_sample_profile_payload())

    client = LeetCodeClient(
        settings=Settings(integration_max_retries=0),
        transport=httpx.MockTransport(handler),
    )
    try:
        profile = await LeetCodeProfileAdapter(client).get_profile_details("lee215")
        assert profile.username == "lee215"
        assert profile.display_name == "lee"
        assert profile.bio == "Lee codes for fun"
        assert profile.country == "China"
        assert profile.github_url == "https://github.com/lee215"
        assert profile.ranking == 96062

        minimal = await LeetCodeProfileAdapter(client).get_profile_details("minimal_user")
        assert minimal.display_name == "minimal_user"
        assert minimal.bio is None
        assert minimal.country is None
        assert minimal.github_url is None
        assert minimal.ranking is None

        stats = await LeetCodeStatisticsAdapter(client).get_statistics("lee215")
        assert stats.total_solved == 719
        assert stats.easy_solved == 129
        assert stats.medium_solved == 432
        assert stats.hard_solved == 158
        assert stats.accepted_submissions == 2149
        assert stats.total_submissions == 4973
        assert stats.acceptance_rate == round((2149 / 4973) * 100.0, 2)
    finally:
        await client.aclose()


async def test_leetcode_submissions_normalization_and_dedup() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        import json

        req = json.loads(request.read().decode("utf-8"))
        assert req["variables"]["limit"] == 25
        return httpx.Response(
            200,
            json={
                "data": {
                    "recentSubmissionList": [
                        {
                            "id": "2215876153",
                            "title": "Two Sum",
                            "titleSlug": "two-sum",
                            "timestamp": "1766090000",
                            "statusDisplay": "Accepted",
                            "lang": "python3",
                            "difficulty": "easy",
                        },
                        {
                            "id": None,
                            "title": "3Sum",
                            "titleSlug": "3sum",
                            "timestamp": "2026-12-18T12:00:00-05:00",
                            "statusDisplay": "Wrong Answer",
                            "lang": "cpp",
                        },
                    ]
                }
            },
        )

    client = LeetCodeClient(
        settings=Settings(integration_max_retries=0),
        transport=httpx.MockTransport(handler),
    )
    try:
        items = await LeetCodeSubmissionAdapter(client).get_submissions("lee215", limit=25)
        assert len(items) == 2
        assert items[0].submission_id == "2215876153"
        assert items[0].difficulty == "Easy"
        assert items[0].submitted_at.tzinfo == UTC
        assert build_submission_dedup_key(items[0]) == "id:2215876153"

        assert items[1].submission_id is None
        assert items[1].difficulty == "unknown"
        assert items[1].status == "Wrong Answer"
        assert items[1].submitted_at == datetime(2026, 12, 18, 17, 0, 0, tzinfo=UTC)
        assert build_submission_dedup_key(items[1]).startswith("hash:")
    finally:
        await client.aclose()


async def test_leetcode_error_handling_and_bounded_retries() -> None:
    calls = 0

    def flaky_handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(503)
        return httpx.Response(200, json=_sample_profile_payload())

    flaky_client = LeetCodeClient(
        settings=Settings(integration_max_retries=1),
        transport=httpx.MockTransport(flaky_handler),
    )
    try:
        prof = await LeetCodeProfileAdapter(flaky_client).get_profile_details("lee215")
        assert prof.username == "lee215"
        assert calls == 2
    finally:
        await flaky_client.aclose()

    permanent_calls = 0

    def status_handler(request: httpx.Request) -> httpx.Response:
        nonlocal permanent_calls
        permanent_calls += 1
        body = request.read().decode("utf-8")
        if "err401" in body:
            return httpx.Response(401)
        if "err403" in body:
            return httpx.Response(403)
        if "err404" in body:
            return httpx.Response(404)
        if "err429" in body:
            return httpx.Response(429, headers={"Retry-After": "0"})
        if "err500" in body:
            return httpx.Response(500)
        if "gql_missing" in body:
            return httpx.Response(
                200,
                json={"errors": [{"message": "That user does not exist."}], "data": None},
            )
        if "gql_bad" in body:
            return httpx.Response(
                200,
                json={"errors": [{"message": "Syntax error"}], "data": None},
            )
        if "bad_json" in body:
            return httpx.Response(200, content=b"not-json")
        if "timeout" in body:
            raise httpx.ReadTimeout("timed out")
        raise httpx.ConnectError("connection failed")

    client = LeetCodeClient(
        settings=Settings(integration_max_retries=0),
        transport=httpx.MockTransport(status_handler),
    )
    try:
        with pytest.raises(ProviderAuthenticationError):
            await client.get_user_profile("err401")
        with pytest.raises(ProviderResponseError):
            await client.get_user_profile("err403")
        with pytest.raises(ProviderNotFoundError):
            await client.get_user_profile("err404")
        with pytest.raises(ProviderRateLimitError):
            await client.get_user_profile("err429")
        with pytest.raises(ProviderResponseError):
            await client.get_user_profile("err500")
        with pytest.raises(ProviderNotFoundError):
            await client.get_user_profile("gql_missing")
        with pytest.raises(ProviderResponseError):
            await client.get_user_profile("gql_bad")
        with pytest.raises(ProviderResponseError):
            await client.get_user_profile("bad_json")
        with pytest.raises(ProviderConnectionError):
            await client.get_user_profile("timeout")
        with pytest.raises(ProviderConnectionError):
            await client.get_user_profile("connect_err")
        assert permanent_calls == 10
    finally:
        await client.aclose()


async def test_leetcode_sync_orchestration_and_cache_isolation() -> None:
    dev_id = uuid4()
    lc_id = uuid4()
    job_id = uuid4()
    now = datetime.now(UTC)

    dev_profile = DeveloperProfile(id=dev_id, slug="lee215", display_name="lee215", timezone="UTC")
    lc_profile = LeetCodeProfile(
        id=lc_id,
        developer_profile_id=dev_id,
        username="lee215",
        profile_url="https://leetcode.com/u/lee215/",
        last_synced_at=now,
    )
    job = SyncJob(
        id=job_id,
        developer_profile_id=dev_id,
        provider="leetcode",
        status="pending",
        attempts=0,
    )

    profile_repo = AsyncMock()
    profile_repo.get_or_create.return_value = dev_profile
    profile_repo.upsert_leetcode_profile.return_value = lc_profile

    lc_sub_repo = AsyncMock()
    lc_sub_repo.upsert_submissions.return_value = 2

    sync_repo = AsyncMock()
    sync_repo.get_by_id.return_value = job
    sync_repo.mark_succeeded.return_value = SyncJob(
        id=job_id,
        developer_profile_id=dev_id,
        provider="leetcode",
        status="succeeded",
        attempts=1,
        records_processed=4,
    )

    activity_service = AsyncMock()
    cache = AsyncMock()

    def handler(request: httpx.Request) -> httpx.Response:
        body = request.read().decode("utf-8")
        if "recentSubmissionList" in body:
            return httpx.Response(
                200,
                json={
                    "data": {
                        "recentSubmissionList": [
                            {
                                "id": "10",
                                "title": "Two Sum",
                                "titleSlug": "two-sum",
                                "timestamp": "1766090000",
                                "statusDisplay": "Accepted",
                                "lang": "python3",
                            },
                            {
                                "id": "11",
                                "title": "3Sum",
                                "titleSlug": "3sum",
                                "timestamp": "1766090100",
                                "statusDisplay": "Accepted",
                                "lang": "python3",
                            },
                        ]
                    }
                },
            )
        return httpx.Response(200, json=_sample_profile_payload())

    client = LeetCodeClient(
        settings=Settings(integration_max_retries=0),
        transport=httpx.MockTransport(handler),
    )
    try:
        orchestrator = SyncOrchestrationService(
            profile_repo=profile_repo,
            github_activity_repo=AsyncMock(),
            leetcode_submission_repo=lc_sub_repo,
            sync_job_repo=sync_repo,
            activity_service=activity_service,
            cache=cache,
        )
        result = await orchestrator.sync_leetcode_user(
            developer_slug="lee215",
            leetcode_username="lee215",
            profile_adapter=LeetCodeProfileAdapter(client),
            submission_adapter=LeetCodeSubmissionAdapter(client),
            statistics_adapter=LeetCodeStatisticsAdapter(client),
            job_id=job_id,
            limit=20,
            celery_task_id="lc-celery-1",
        )
        assert result.status == "succeeded"
        assert result.records_processed == 4
        profile_repo.upsert_leetcode_profile.assert_awaited_once()
        lc_sub_repo.upsert_submissions.assert_awaited_once()
        activity_service.rebuild_daily_calendar.assert_awaited_once_with("lee215")

        cache.delete.assert_any_await(CacheKeys.leetcode_profile("lee215"))
        cache.delete.assert_any_await(CacheKeys.leetcode_statistics("lee215"))
        cache.delete_pattern.assert_any_await("gitlee:v1:leetcode:submissions:lee215:*")

        deleted_keys = [call.args[0] for call in cache.delete.await_args_list]
        deleted_patterns = [call.args[0] for call in cache.delete_pattern.await_args_list]
        assert all("github" not in k for k in deleted_keys + deleted_patterns)
    finally:
        await client.aclose()


async def test_leetcode_sync_failure_marks_job_failed() -> None:
    dev_id = uuid4()
    job_id = uuid4()
    dev_profile = DeveloperProfile(id=dev_id, slug="nobody", display_name="nobody", timezone="UTC")
    job = SyncJob(id=job_id, developer_profile_id=dev_id, provider="leetcode", status="pending")

    profile_repo = AsyncMock()
    profile_repo.get_or_create.return_value = dev_profile
    sync_repo = AsyncMock()
    sync_repo.get_by_id.return_value = job

    client = LeetCodeClient(
        settings=Settings(integration_max_retries=0),
        transport=httpx.MockTransport(lambda _: httpx.Response(404)),
    )
    try:
        orchestrator = SyncOrchestrationService(
            profile_repo=profile_repo,
            github_activity_repo=AsyncMock(),
            leetcode_submission_repo=AsyncMock(),
            sync_job_repo=sync_repo,
            activity_service=AsyncMock(),
            cache=AsyncMock(),
        )
        with pytest.raises(ProviderNotFoundError):
            await orchestrator.sync_leetcode_user(
                developer_slug="nobody",
                leetcode_username="nobody",
                profile_adapter=LeetCodeProfileAdapter(client),
                submission_adapter=LeetCodeSubmissionAdapter(client),
                statistics_adapter=LeetCodeStatisticsAdapter(client),
                job_id=job_id,
            )
        sync_repo.mark_failed.assert_awaited_once()
        sync_repo.mark_succeeded.assert_not_called()
    finally:
        await client.aclose()


def test_sync_leetcode_user_task_celery_metadata() -> None:
    assert sync_leetcode_user_task.name == "gitlee.tasks.sync_leetcode_user"
    assert sync_leetcode_user_task.max_retries == 3
    assert sync_leetcode_user_task.acks_late is True
    assert sync_leetcode_user_task.retry_backoff is True


@pytest.mark.live
async def test_live_leetcode_graphql_retrieval() -> None:
    if os.environ.get("GITLEE_RUN_LIVE_TESTS") != "1":
        pytest.skip("Set GITLEE_RUN_LIVE_TESTS=1 to run live LeetCode verification.")

    client = LeetCodeClient(settings=Settings(integration_max_retries=1))
    try:
        profile = await LeetCodeProfileAdapter(client).get_profile_details("lee215")
        stats = await LeetCodeStatisticsAdapter(client).get_statistics("lee215")
        submissions = await LeetCodeSubmissionAdapter(client).get_submissions("lee215", limit=5)
        assert profile.username.lower() == "lee215"
        assert stats.total_solved > 0
        assert isinstance(submissions, list)
    finally:
        await client.aclose()
