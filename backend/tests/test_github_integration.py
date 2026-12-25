from datetime import UTC, date, datetime
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest

from app.cache.keys import CacheKeys
from app.core.config import Settings
from app.integrations.base import (
    ProviderAuthenticationError,
    ProviderNotFoundError,
    ProviderResponseError,
)
from app.integrations.github import (
    GitHubActivityAdapter,
    GitHubClient,
    GitHubContributionAdapter,
    GitHubProfileAdapter,
)
from app.models.github import GitHubProfile
from app.models.profile import DeveloperProfile
from app.models.sync_job import SyncJob
from app.services.sync import SyncOrchestrationService
from app.tasks.jobs.sync import sync_github_user_task


async def test_github_profile_details_parsing_and_404() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/users/torvalds":
            return httpx.Response(
                200,
                json={
                    "id": 1024025,
                    "login": "torvalds",
                    "name": "Linus Torvalds",
                    "avatar_url": "https://avatars.githubusercontent.com/u/1024025",
                    "bio": "Creator of Linux and Git",
                    "public_repos": 11,
                    "followers": 210000,
                    "following": 0,
                    "html_url": "https://github.com/torvalds",
                },
            )
        return httpx.Response(404)

    client = GitHubClient(
        settings=Settings(integration_max_retries=0),
        transport=httpx.MockTransport(handler),
    )
    try:
        adapter = GitHubProfileAdapter(client)
        profile = await adapter.get_profile_details("torvalds")
        assert profile.username == "torvalds"
        assert profile.provider_user_id == "1024025"
        assert profile.display_name == "Linus Torvalds"
        assert profile.bio == "Creator of Linux and Git"
        assert profile.public_repos == 11
        assert profile.followers == 210000
        assert profile.following == 0

        with pytest.raises(ProviderNotFoundError):
            await adapter.get_profile_details("deleted-user")
    finally:
        await client.aclose()


async def test_github_contributions_chunking_auth_and_graphql_errors() -> None:
    requested_windows: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.headers.get("Authorization") == "Bearer bad-token":
            return httpx.Response(401)
        payload = request.read().decode("utf-8")
        if "missing-user" in payload:
            return httpx.Response(
                200,
                json={"errors": [{"type": "NOT_FOUND", "message": "User not found"}]},
            )
        import json

        body = json.loads(payload)
        variables = body["variables"]
        requested_windows.append((variables["from"], variables["to"]))
        day_str = variables["from"][:10]
        return httpx.Response(
            200,
            json={
                "data": {
                    "user": {
                        "contributionsCollection": {
                            "contributionCalendar": {
                                "weeks": [
                                    {
                                        "contributionDays": [
                                            {"date": day_str, "contributionCount": 3}
                                        ]
                                    }
                                ]
                            }
                        }
                    }
                }
            },
        )

    client = GitHubClient(
        settings=Settings(github_token="valid-token", integration_max_retries=0),
        transport=httpx.MockTransport(handler),
    )
    try:
        adapter = GitHubContributionAdapter(client)
        # 400-day range should split into 2 GraphQL windows (<= 365 days each)
        items = await adapter.get_contributions(
            "octocat",
            start_date=date(2025, 1, 1),
            end_date=date(2026, 2, 4),
        )
        assert len(requested_windows) == 2
        assert len(items) == 2
        assert items[0].date == date(2025, 1, 1)

        with pytest.raises(ProviderNotFoundError):
            await adapter.get_contributions("missing-user")
    finally:
        await client.aclose()

    bad_client = GitHubClient(
        settings=Settings(github_token="bad-token", integration_max_retries=0),
        transport=httpx.MockTransport(handler),
    )
    try:
        with pytest.raises(ProviderAuthenticationError):
            await GitHubContributionAdapter(bad_client).get_contributions("octocat")
    finally:
        await bad_client.aclose()


async def test_github_activity_events_parsing_with_commits() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=[
                {
                    "id": "evt-100",
                    "type": "PushEvent",
                    "repo": {"name": "octocat/Hello-World"},
                    "created_at": "2026-12-18T15:30:00Z",
                    "payload": {
                        "ref": "refs/heads/main",
                        "size": 1,
                        "commits": [
                            {
                                "sha": "abc1234",
                                "message": "feat: add health endpoint",
                                "url": "https://api.github.com/repos/octocat/Hello-World/commits/abc1234",
                                "author": {"name": "Octocat"},
                            }
                        ],
                    },
                },
                {
                    "id": "evt-101",
                    "type": "WatchEvent",
                    "repo": {"name": "fastapi/fastapi"},
                    "created_at": "2026-12-18T16:00:00Z",
                    "payload": {"action": "started"},
                },
            ],
        )

    client = GitHubClient(
        settings=Settings(integration_max_retries=0),
        transport=httpx.MockTransport(handler),
    )
    try:
        events = await GitHubActivityAdapter(client).get_recent_events("octocat", limit=10)
        assert len(events) == 2
        assert events[0].event_id == "evt-100"
        assert events[0].repo_name == "octocat/Hello-World"
        assert events[0].branch == "main"
        assert events[0].commit_count == 1
        assert events[0].commits[0].sha == "abc1234"
        assert events[1].event_type == "WatchEvent"
        assert events[1].commit_count == 0
    finally:
        await client.aclose()


async def test_github_http_500_raises_provider_response_error() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    client = GitHubClient(
        settings=Settings(integration_max_retries=0),
        transport=httpx.MockTransport(handler),
    )
    try:
        with pytest.raises(ProviderResponseError):
            await client.fetch_user("octocat")
    finally:
        await client.aclose()


async def test_sync_orchestration_persists_invalidates_cache_and_tracks_job() -> None:
    dev_id = uuid4()
    gh_id = uuid4()
    job_id = uuid4()
    now = datetime.now(UTC)

    dev_profile = DeveloperProfile(
        id=dev_id, slug="octocat", display_name="octocat", timezone="UTC"
    )
    gh_profile = GitHubProfile(
        id=gh_id,
        developer_profile_id=dev_id,
        username="octocat",
        profile_url="https://github.com/octocat",
        last_synced_at=now,
    )
    job = SyncJob(
        id=job_id,
        developer_profile_id=dev_id,
        provider="github",
        status="pending",
        attempts=0,
    )

    profile_repo = AsyncMock()
    profile_repo.get_or_create.return_value = dev_profile
    profile_repo.upsert_github_profile.return_value = gh_profile

    gh_activity_repo = AsyncMock()
    gh_activity_repo.upsert_activities.return_value = 2

    gh_event_repo = AsyncMock()
    gh_event_repo.upsert_events.return_value = 1

    sync_repo = AsyncMock()
    sync_repo.get_by_id.return_value = job
    sync_repo.mark_succeeded.return_value = SyncJob(
        id=job_id,
        developer_profile_id=dev_id,
        provider="github",
        status="succeeded",
        attempts=1,
        records_processed=4,
    )

    activity_service = AsyncMock()
    cache = AsyncMock()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/users/octocat":
            return httpx.Response(
                200,
                json={
                    "id": 583231,
                    "login": "octocat",
                    "name": "The Octocat",
                    "html_url": "https://github.com/octocat",
                    "public_repos": 8,
                    "followers": 100,
                    "following": 5,
                },
            )
        if request.url.path == "/users/octocat/events/public":
            return httpx.Response(
                200,
                json=[
                    {
                        "id": "e1",
                        "type": "PushEvent",
                        "repo": {"name": "octocat/Hello-World"},
                        "created_at": "2026-12-18T12:00:00Z",
                        "payload": {"size": 1, "commits": [{"sha": "111", "message": "init"}]},
                    }
                ],
            )
        return httpx.Response(
            200,
            json={
                "data": {
                    "user": {
                        "contributionsCollection": {
                            "contributionCalendar": {
                                "weeks": [
                                    {
                                        "contributionDays": [
                                            {"date": "2026-12-17", "contributionCount": 2},
                                            {"date": "2026-12-18", "contributionCount": 3},
                                        ]
                                    }
                                ]
                            }
                        }
                    }
                }
            },
        )

    client = GitHubClient(
        settings=Settings(github_token="tok", integration_max_retries=0),
        transport=httpx.MockTransport(handler),
    )
    try:
        orchestrator = SyncOrchestrationService(
            profile_repo=profile_repo,
            github_activity_repo=gh_activity_repo,
            leetcode_submission_repo=AsyncMock(),
            sync_job_repo=sync_repo,
            activity_service=activity_service,
            github_event_repo=gh_event_repo,
            cache=cache,
        )
        result = await orchestrator.sync_github_user(
            developer_slug="octocat",
            github_username="octocat",
            profile_adapter=GitHubProfileAdapter(client),
            contribution_adapter=GitHubContributionAdapter(client),
            activity_adapter=GitHubActivityAdapter(client),
            job_id=job_id,
            celery_task_id="celery-xyz",
        )
        assert result.status == "succeeded"
        assert result.records_processed == 4
        profile_repo.upsert_github_profile.assert_awaited_once()
        gh_event_repo.upsert_events.assert_awaited_once()
        gh_activity_repo.upsert_activities.assert_awaited_once()
        activity_service.rebuild_daily_calendar.assert_awaited_once_with("octocat")
        cache.delete.assert_any_await(CacheKeys.github_profile("octocat"))
        cache.delete_pattern.assert_any_await("gitlee:v1:github:contributions:octocat:*")
        cache.delete_pattern.assert_any_await("gitlee:v1:github:activity:octocat:*")
    finally:
        await client.aclose()


def test_sync_github_user_task_celery_metadata() -> None:
    assert sync_github_user_task.name == "gitlee.tasks.sync_github_user"
    assert sync_github_user_task.max_retries == 3
    assert sync_github_user_task.acks_late is True
    assert sync_github_user_task.retry_backoff is True


async def test_github_placeholder_and_absent_token_public_rest_succeeds() -> None:
    seen_auth_headers: list[str | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_auth_headers.append(request.headers.get("authorization"))
        if request.headers.get("authorization"):
            return httpx.Response(401, json={"message": "Bad credentials"})
        if request.url.path == "/users/AmitKun07":
            return httpx.Response(
                200,
                json={
                    "id": 99001,
                    "login": "AmitKun07",
                    "name": "Amit Kumar",
                    "html_url": "https://github.com/AmitKun07",
                    "public_repos": 12,
                    "followers": 3,
                    "following": 5,
                },
            )
        if request.url.path == "/users/AmitKun07/events/public":
            return httpx.Response(200, json=[])
        return httpx.Response(404)

    for raw_token in (None, "", "REPLACE_WITH_GITHUB_PAT"):
        seen_auth_headers.clear()
        settings = Settings(_env_file=None, github_token=raw_token, integration_max_retries=0)
        assert settings.github_token is None

        client = GitHubClient(settings=settings, transport=httpx.MockTransport(handler))
        try:
            assert client.has_token is False
            details = await GitHubProfileAdapter(client).get_profile_details("AmitKun07")
            assert details.username == "AmitKun07"
            assert details.public_repos == 12
            events = await GitHubActivityAdapter(client).get_recent_events("AmitKun07")
            assert events == []
            assert seen_auth_headers == [None, None]
        finally:
            await client.aclose()

        # Without a mock transport override, GraphQL requires an active token.
        live_client = GitHubClient(settings=settings)
        try:
            with pytest.raises(ProviderAuthenticationError, match="GITHUB_TOKEN"):
                await GitHubContributionAdapter(live_client).get_contributions("AmitKun07")
        finally:
            await live_client.aclose()


async def test_github_invalid_token_falls_back_on_public_rest_but_fails_graphql(
    caplog: pytest.LogCaptureFixture,
) -> None:
    seen_auth_headers: list[tuple[str, str | None]] = []
    secret_invalid_token = "ghp_invalidexpiredtoken999999"

    def handler(request: httpx.Request) -> httpx.Response:
        auth = request.headers.get("authorization")
        seen_auth_headers.append((request.url.path, auth))
        if auth is not None:
            return httpx.Response(401, json={"message": "Bad credentials"})
        if request.url.path == "/users/AmitKun07":
            return httpx.Response(
                200,
                json={
                    "id": 99001,
                    "login": "AmitKun07",
                    "name": "Amit Kumar",
                    "html_url": "https://github.com/AmitKun07",
                    "public_repos": 12,
                    "followers": 3,
                    "following": 5,
                },
            )
        return httpx.Response(404)

    settings = Settings(
        _env_file=None, github_token=secret_invalid_token, integration_max_retries=0
    )
    client = GitHubClient(settings=settings, transport=httpx.MockTransport(handler))
    try:
        details = await GitHubProfileAdapter(client).get_profile_details("AmitKun07")
        assert details.username == "AmitKun07"
        assert client.has_token is False
        assert seen_auth_headers == [
            ("/users/AmitKun07", f"Bearer {secret_invalid_token}"),
            ("/users/AmitKun07", None),
        ]
        assert secret_invalid_token not in caplog.text

        # GraphQL must never silently drop auth and must still raise ProviderAuthenticationError.
        with pytest.raises(ProviderAuthenticationError, match="rejected"):
            await GitHubContributionAdapter(client).get_contributions("AmitKun07")
    finally:
        await client.aclose()


async def test_github_valid_token_sends_bearer_on_rest_and_graphql() -> None:
    seen_auth_headers: list[tuple[str, str | None]] = []
    valid_token = "ghp_validtoken1234567890"

    def handler(request: httpx.Request) -> httpx.Response:
        auth = request.headers.get("authorization")
        seen_auth_headers.append((request.url.path, auth))
        if auth != f"Bearer {valid_token}":
            return httpx.Response(401, json={"message": "Bad credentials"})
        if request.url.path == "/users/AmitKun07":
            return httpx.Response(
                200,
                json={
                    "id": 99001,
                    "login": "AmitKun07",
                    "name": "Amit Kumar",
                    "html_url": "https://github.com/AmitKun07",
                    "public_repos": 15,
                    "followers": 4,
                    "following": 6,
                },
            )
        return httpx.Response(
            200,
            json={
                "data": {
                    "user": {
                        "contributionsCollection": {
                            "contributionCalendar": {
                                "weeks": [
                                    {
                                        "contributionDays": [
                                            {"date": "2026-12-24", "contributionCount": 4}
                                        ]
                                    }
                                ]
                            }
                        }
                    }
                }
            },
        )

    settings = Settings(_env_file=None, github_token=valid_token, integration_max_retries=0)
    client = GitHubClient(settings=settings, transport=httpx.MockTransport(handler))
    try:
        assert client.has_token is True
        details = await GitHubProfileAdapter(client).get_profile_details("AmitKun07")
        assert details.public_repos == 15
        contribs = await GitHubContributionAdapter(client).get_contributions("AmitKun07")
        assert len(contribs) == 1
        assert contribs[0].contribution_count == 4
        assert seen_auth_headers == [
            ("/users/AmitKun07", f"Bearer {valid_token}"),
            ("/graphql", f"Bearer {valid_token}"),
        ]
    finally:
        await client.aclose()
