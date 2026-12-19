from datetime import date

import httpx
import pytest

from app.core.config import Settings
from app.integrations.base import ProviderNotFoundError, ProviderRateLimitError
from app.integrations.github import (
    GitHubActivityAdapter,
    GitHubClient,
    GitHubContributionAdapter,
    GitHubProfileAdapter,
)
from app.integrations.leetcode import (
    LeetCodeClient,
    LeetCodeProfileAdapter,
    LeetCodeStatisticsAdapter,
    LeetCodeSubmissionAdapter,
)


async def test_github_adapters_with_mock_transport() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/users/octocat":
            return httpx.Response(
                200,
                json={
                    "login": "octocat",
                    "name": "The Octocat",
                    "avatar_url": "https://example.com/avatar.png",
                    "html_url": "https://github.com/octocat",
                },
                headers={"X-RateLimit-Limit": "60", "X-RateLimit-Remaining": "59"},
            )
        if request.url.path == "/graphql":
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
                                                {"date": "2026-12-17", "contributionCount": 3},
                                                {"date": "2026-12-18", "contributionCount": 5},
                                            ]
                                        }
                                    ]
                                }
                            }
                        }
                    }
                },
            )
        if request.url.path == "/users/octocat/events/public":
            return httpx.Response(
                200,
                json=[
                    {"type": "PushEvent", "created_at": "2026-12-18T10:00:00Z"},
                    {"type": "PushEvent", "created_at": "2026-12-18T11:00:00Z"},
                    {"type": "PullRequestEvent", "created_at": "2026-12-18T12:00:00Z"},
                ],
            )
        return httpx.Response(404)

    settings = Settings(integration_max_retries=0)
    client = GitHubClient(settings=settings, transport=httpx.MockTransport(handler))
    try:
        profile = await GitHubProfileAdapter(client).get_profile("octocat")
        assert profile.username == "octocat"
        assert profile.platform == "github"

        contributions = await GitHubContributionAdapter(client).get_contributions("octocat")
        assert len(contributions) == 2
        assert contributions[1].date == date(2026, 12, 18)
        assert contributions[1].contribution_count == 5

        events = await GitHubActivityAdapter(client).get_recent_activity("octocat")
        assert {(e.contribution_type, e.contribution_count) for e in events} == {
            ("PushEvent", 2),
            ("PullRequestEvent", 1),
        }
        assert client.last_rate_limit is not None
    finally:
        await client.aclose()


async def test_github_client_rate_limit_and_retry() -> None:
    attempts = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(503)
        return httpx.Response(
            403,
            headers={"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1766102400"},
        )

    settings = Settings(integration_max_retries=1)
    client = GitHubClient(settings=settings, transport=httpx.MockTransport(handler))
    try:
        with pytest.raises(ProviderRateLimitError) as exc_info:
            await client.fetch_user("octocat")
        assert attempts == 2
        assert exc_info.value.reset_at is not None
    finally:
        await client.aclose()


async def test_leetcode_adapters_with_mock_transport() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = request.read().decode("utf-8")
        if "getUserProfile" in body and "missing" in body:
            return httpx.Response(200, json={"data": {"matchedUser": None}})
        if "getUserProfile" in body:
            return httpx.Response(
                200,
                json={
                    "data": {
                        "matchedUser": {
                            "username": "algo_dev",
                            "profile": {
                                "realName": "Algo Dev",
                                "userAvatar": "https://example.com/lc.png",
                                "ranking": 1234,
                            },
                            "submitStats": {
                                "acSubmissionNum": [
                                    {"difficulty": "All", "count": 150},
                                    {"difficulty": "Easy", "count": 80},
                                    {"difficulty": "Medium", "count": 55},
                                    {"difficulty": "Hard", "count": 15},
                                ]
                            },
                        }
                    }
                },
            )
        return httpx.Response(
            200,
            json={
                "data": {
                    "recentSubmissionList": [
                        {
                            "id": "9001",
                            "title": "Two Sum",
                            "titleSlug": "two-sum",
                            "timestamp": "1766090000",
                            "statusDisplay": "Accepted",
                            "lang": "python3",
                        }
                    ]
                }
            },
        )

    settings = Settings(integration_max_retries=0)
    client = LeetCodeClient(settings=settings, transport=httpx.MockTransport(handler))
    try:
        profile_adapter = LeetCodeProfileAdapter(client)
        profile = await profile_adapter.get_profile("algo_dev")
        assert profile.username == "algo_dev"
        assert profile.platform == "leetcode"
        assert profile.profile_url == "https://leetcode.com/u/algo_dev/"

        stats = await LeetCodeStatisticsAdapter(client).get_statistics("algo_dev")
        assert stats.total_solved == 150
        assert stats.hard_solved == 15

        submissions = await LeetCodeSubmissionAdapter(client).get_submissions("algo_dev")
        assert len(submissions) == 1
        assert submissions[0].submission_id == "9001"
        assert submissions[0].status == "Accepted"

        with pytest.raises(ProviderNotFoundError):
            await profile_adapter.get_profile("missing")
    finally:
        await client.aclose()
