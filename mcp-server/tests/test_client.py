from datetime import date

import httpx
import pytest
from pydantic import ValidationError

from app.client.backend_client import (
    BackendConnectionError,
    BackendNotFoundError,
    BackendRateLimitError,
    BackendResponseError,
    BackendTimeoutError,
    BackendUnavailableError,
    BackendValidationError,
    GitleeBackendClient,
)
from app.config import MCPSettings

DEV_UUID = "11111111-1111-1111-1111-111111111111"


def _sample_developer_payload() -> dict[str, object]:
    return {
        "id": DEV_UUID,
        "slug": "amit",
        "display_name": "Amit Kumar",
        "timezone": "Asia/Kolkata",
        "avatar_url": None,
        "bio": "Backend engineer",
        "github_connected": True,
        "leetcode_connected": True,
        "github_profile": {
            "username": "amit-gh",
            "display_name": "Amit GH",
            "profile_url": "https://github.com/amit-gh",
            "public_repos": 12,
            "followers": 34,
            "following": 5,
            "last_synced_at": "2026-12-19T10:00:00Z",
        },
        "leetcode_profile": {
            "username": "amit-lc",
            "display_name": "Amit LC",
            "profile_url": "https://leetcode.com/u/amit-lc/",
            "ranking": 1500,
            "total_solved": 120,
            "easy_solved": 50,
            "medium_solved": 55,
            "hard_solved": 15,
            "last_synced_at": "2026-12-19T10:05:00Z",
        },
        "created_at": "2026-12-01T00:00:00Z",
        "updated_at": "2026-12-19T10:05:00Z",
    }


def _sample_coverage_payload() -> dict[str, object]:
    return {
        "github": {
            "connected": True,
            "synced": True,
            "last_synced_at": "2026-12-19T10:00:00Z",
            "coverage_start": "2026-01-01",
            "coverage_end": "2026-12-19",
            "history_complete": True,
            "limitation": None,
        },
        "leetcode": {
            "connected": True,
            "synced": True,
            "last_synced_at": "2026-12-19T10:05:00Z",
            "coverage_start": "2026-12-18",
            "coverage_end": "2026-12-19",
            "history_complete": False,
            "limitation": "LeetCode recentSubmissionList exposes a bounded recent window.",
        },
    }


def test_settings_validates_backend_url_and_timeout() -> None:
    with pytest.raises(ValidationError):
        MCPSettings(gitlee_api_base_url="ftp://invalid.local")

    with pytest.raises(ValidationError):
        MCPSettings(gitlee_api_base_url="not-a-url")

    with pytest.raises(ValidationError):
        MCPSettings(gitlee_api_timeout_seconds=0)

    valid = MCPSettings(gitlee_api_base_url="http://localhost:8015/")
    assert valid.gitlee_api_base_url == "http://localhost:8015"


async def test_client_endpoints_query_params_and_shared_lifecycle() -> None:
    seen_requests: list[tuple[str, dict[str, str]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_requests.append((request.url.path, dict(request.url.params)))
        path = request.url.path
        if path == "/api/v1/health":
            return httpx.Response(
                200,
                json={
                    "status": "healthy",
                    "service": "Gitlee API",
                    "version": "0.1.0",
                    "environment": "test",
                    "checks": {},
                    "timestamp": "2026-12-19T00:00:00Z",
                },
            )
        if path in ("/api/v1/profiles/amit", "/api/v1/profiles/lookup/github/amit-gh"):
            return httpx.Response(200, json=_sample_developer_payload())
        if path == "/api/v1/github/amit-gh/profile":
            return httpx.Response(200, json=_sample_developer_payload()["github_profile"])
        if path == "/api/v1/github/amit-gh/activity":
            return httpx.Response(
                200,
                json={
                    "username": "amit-gh",
                    "total_events": 1,
                    "items": [
                        {
                            "event_id": "evt-1",
                            "event_type": "PushEvent",
                            "repo_name": "amit-gh/gitlee",
                            "occurred_at": "2026-12-19T09:00:00Z",
                            "branch": "main",
                            "commit_count": 1,
                            "commits": [{"sha": "abc1234", "message": "feat: add mcp"}],
                        }
                    ],
                },
            )
        if path == "/api/v1/leetcode/amit-lc/profile":
            return httpx.Response(200, json=_sample_developer_payload()["leetcode_profile"])
        if path == "/api/v1/leetcode/amit-lc/submissions":
            return httpx.Response(
                200,
                json={
                    "username": "amit-lc",
                    "total_submissions": 1,
                    "limit": 10,
                    "offset": 5,
                    "items": [
                        {
                            "submission_id": "sub-1",
                            "problem_title": "Two Sum",
                            "problem_slug": "two-sum",
                            "difficulty": "Easy",
                            "status": "Accepted",
                            "language": "python3",
                            "submitted_at": "2026-12-19T08:00:00Z",
                        }
                    ],
                },
            )
        if path == "/api/v1/leetcode/amit-lc/statistics":
            return httpx.Response(
                200,
                json={
                    "username": "amit-lc",
                    "ranking": 1500,
                    "total_solved": 120,
                    "easy_solved": 50,
                    "medium_solved": 55,
                    "hard_solved": 15,
                    "acceptance_rate": 64.5,
                    "last_synced_at": "2026-12-19T10:05:00Z",
                },
            )
        summary_block = {
            "github_total": 5,
            "leetcode_total": 3,
            "total_activity": 8,
            "active_days": 1,
            "github_only_days": 0,
            "leetcode_only_days": 0,
            "both_days": 1,
            "average_per_active_day": 8.0,
            "most_active_date": "2026-12-19",
            "most_active_count": 8,
        }
        streaks_block = {
            "current_streak": 1,
            "longest_streak": 4,
            "github_longest_streak": 3,
            "leetcode_longest_streak": 2,
            "total_active_days": 6,
            "last_active_date": "2026-12-19",
            "timezone": "Asia/Kolkata",
            "based_on_recorded_activity": True,
        }
        if path == "/api/v1/activity/amit/calendar":
            return httpx.Response(
                200,
                json={
                    "developer": {
                        "slug": "amit",
                        "display_name": "Amit Kumar",
                        "timezone": "Asia/Kolkata",
                    },
                    "range": {"start_date": "2026-01-01", "end_date": "2026-12-31"},
                    "summary": summary_block,
                    "days": [
                        {
                            "date": "2026-12-19",
                            "timezone": "Asia/Kolkata",
                            "github_count": 5,
                            "leetcode_count": 3,
                            "total_activity": 8,
                            "activity_type": "both",
                            "intensity": 3,
                        }
                    ],
                    "coverage": _sample_coverage_payload(),
                },
            )
        if path == "/api/v1/activity/amit/summary":
            return httpx.Response(
                200,
                json={
                    "developer": {
                        "slug": "amit",
                        "display_name": "Amit Kumar",
                        "timezone": "Asia/Kolkata",
                    },
                    "range": {"start_date": "2026-01-01", "end_date": "2026-12-31"},
                    "summary": summary_block,
                    "streaks": streaks_block,
                    "coverage": _sample_coverage_payload(),
                },
            )
        if path == "/api/v1/activity/amit/streaks":
            return httpx.Response(
                200,
                json={
                    "developer": {
                        "slug": "amit",
                        "display_name": "Amit Kumar",
                        "timezone": "Asia/Kolkata",
                    },
                    "streaks": streaks_block,
                    "coverage": _sample_coverage_payload(),
                },
            )
        raise AssertionError(f"Unexpected path {path}")

    settings = MCPSettings(gitlee_api_base_url="http://mock-backend")
    async with GitleeBackendClient(
        settings=settings, transport=httpx.MockTransport(handler)
    ) as client:
        assert not client.is_closed
        raw_pool = client._client
        assert (await client.get_health()).status == "healthy"
        assert (await client.get_developer_profile("amit")).slug == "amit"
        assert (await client.lookup_developer("github", "amit-gh")).slug == "amit"
        assert (await client.get_github_profile("amit-gh")).public_repos == 12
        assert (await client.get_github_activity("amit-gh", limit=15)).total_events == 1
        assert (await client.get_leetcode_profile("amit-lc")).total_solved == 120
        subs = await client.get_leetcode_submissions(
            "amit-lc",
            limit=10,
            offset=5,
            difficulty="Easy",
            status="Accepted",
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 19),
        )
        assert subs.items[0].problem_title == "Two Sum"
        assert (await client.get_leetcode_statistics("amit-lc")).acceptance_rate == 64.5
        cal = await client.get_activity_calendar(
            "amit", start_date=date(2026, 1, 1), end_date=date(2026, 12, 31)
        )
        assert cal.days[0].activity_type == "both"
        assert (
            await client.get_activity_summary(
                "amit", start_date=date(2026, 1, 1), end_date=date(2026, 12, 31)
            )
        ).streaks.current_streak == 1
        assert (await client.get_activity_streaks("amit")).streaks.longest_streak == 4
        # Verify the same shared AsyncClient instance handled all calls
        assert client._client is raw_pool

    assert client.is_closed
    assert (
        "/api/v1/leetcode/amit-lc/submissions",
        {
            "limit": "10",
            "offset": "5",
            "difficulty": "Easy",
            "status": "Accepted",
            "start_date": "2026-12-01",
            "end_date": "2026-12-19",
        },
    ) in seen_requests


@pytest.mark.parametrize(
    ("status_code", "body", "exc_cls", "expected_fragment"),
    [
        (404, {"detail": "Profile not found"}, BackendNotFoundError, "Profile not found"),
        (422, {"detail": "Invalid date range"}, BackendValidationError, "Invalid date range"),
        (429, {"detail": "Too many requests"}, BackendRateLimitError, "Too many requests"),
        (
            500,
            {"detail": "Traceback secret_token leaked"},
            BackendResponseError,
            "Internal Gitlee backend error (HTTP 500)",
        ),
        (502, {"detail": "Upstream down"}, BackendUnavailableError, "Upstream down"),
        (503, None, BackendUnavailableError, "unavailable (HTTP 503)"),
    ],
)
async def test_client_maps_http_errors_safely(
    status_code: int,
    body: dict[str, object] | None,
    exc_cls: type[Exception],
    expected_fragment: str,
) -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        if body is None:
            return httpx.Response(status_code, text="<html>Service Unavailable</html>")
        return httpx.Response(status_code, json=body)

    settings = MCPSettings(gitlee_api_base_url="http://mock-backend")
    async with GitleeBackendClient(
        settings=settings, transport=httpx.MockTransport(handler)
    ) as client:
        with pytest.raises(exc_cls) as exc_info:
            await client.get_developer_profile("amit")
        assert expected_fragment in str(exc_info.value)
        assert "secret_token" not in str(exc_info.value)


async def test_client_handles_timeout_connection_invalid_json_and_bad_schema() -> None:
    settings = MCPSettings(
        gitlee_api_base_url="http://mock-backend",
        gitlee_api_timeout_seconds=2.5,
    )

    async with GitleeBackendClient(
        settings=settings,
        transport=httpx.MockTransport(lambda _: (_ for _ in ()).throw(httpx.ReadTimeout("slow"))),
    ) as timeout_client:
        with pytest.raises(BackendTimeoutError, match="timed out after 2.5s"):
            await timeout_client.get_developer_profile("amit")

    async with GitleeBackendClient(
        settings=settings,
        transport=httpx.MockTransport(
            lambda _: (_ for _ in ()).throw(httpx.ConnectError("refused"))
        ),
    ) as conn_client:
        with pytest.raises(BackendConnectionError, match="Unable to reach Gitlee API"):
            await conn_client.get_developer_profile("amit")

    async with GitleeBackendClient(
        settings=settings,
        transport=httpx.MockTransport(lambda _: httpx.Response(200, text="not-json")),
    ) as bad_json_client:
        with pytest.raises(BackendResponseError, match="Invalid JSON payload"):
            await bad_json_client.get_github_profile("octocat")

    async with GitleeBackendClient(
        settings=settings,
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json={"unexpected": True})),
    ) as bad_schema_client:
        with pytest.raises(BackendResponseError, match="Unexpected response schema"):
            await bad_schema_client.get_github_profile("octocat")


async def test_client_forwards_explicit_session_token_header() -> None:
    captured_headers: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured_headers.update(dict(request.headers))
        return httpx.Response(
            200,
            json={
                "status": "healthy",
                "service": "Gitlee API",
                "version": "0.1.0",
                "environment": "test",
                "checks": {},
                "timestamp": "2026-12-20T00:00:00Z",
            },
        )

    settings = MCPSettings(
        gitlee_api_base_url="http://mock-backend",
        gitlee_session_token="sess-token-xyz",
    )
    async with GitleeBackendClient(
        settings=settings, transport=httpx.MockTransport(handler)
    ) as client:
        await client.get_health()

    assert captured_headers.get("x-gitlee-session") == "sess-token-xyz"
