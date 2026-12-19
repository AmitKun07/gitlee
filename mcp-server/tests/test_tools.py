import json

import httpx
import pytest
from mcp.server.fastmcp.exceptions import ToolError

from app.client.backend_client import GitleeBackendClient
from app.config import MCPSettings
from app.server import create_mcp_server

EXPECTED_TOOLS = {
    "gitlee_health",
    "get_developer_profile",
    "lookup_developer",
    "get_github_profile",
    "get_github_activity",
    "get_leetcode_profile",
    "get_leetcode_submissions",
    "get_leetcode_statistics",
    "get_unified_activity",
    "get_activity_summary",
    "get_activity_streaks",
}

DEV_UUID = "11111111-1111-1111-1111-111111111111"


def _mock_success_transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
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
        profile_payload = {
            "id": DEV_UUID,
            "slug": "amit",
            "display_name": "Amit Kumar",
            "timezone": "Asia/Kolkata",
            "avatar_url": None,
            "bio": None,
            "github_connected": True,
            "leetcode_connected": True,
            "github_profile": {
                "username": "amit-gh",
                "display_name": "Amit GH",
                "profile_url": "https://github.com/amit-gh",
                "public_repos": 12,
                "followers": 3,
                "following": 1,
                "last_synced_at": "2026-12-19T10:00:00Z",
            },
            "leetcode_profile": {
                "username": "amit-lc",
                "display_name": "Amit LC",
                "profile_url": "https://leetcode.com/u/amit-lc/",
                "ranking": 999,
                "total_solved": 80,
                "easy_solved": 40,
                "medium_solved": 30,
                "hard_solved": 10,
                "last_synced_at": "2026-12-19T10:05:00Z",
            },
            "created_at": "2026-12-01T00:00:00Z",
            "updated_at": "2026-12-19T10:05:00Z",
        }
        if path in ("/api/v1/profiles/amit", "/api/v1/profiles/lookup/leetcode/amit-lc"):
            return httpx.Response(200, json=profile_payload)
        if path == "/api/v1/github/amit-gh/profile":
            return httpx.Response(200, json=profile_payload["github_profile"])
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
                            "repo_name": "amit-gh/repo",
                            "occurred_at": "2026-12-19T09:00:00Z",
                            "branch": "main",
                            "commit_count": 2,
                            "commits": [{"sha": "deadbeef", "message": "init"}],
                        }
                    ],
                },
            )
        if path == "/api/v1/leetcode/amit-lc/profile":
            return httpx.Response(200, json=profile_payload["leetcode_profile"])
        if path == "/api/v1/leetcode/amit-lc/submissions":
            return httpx.Response(
                200,
                json={
                    "username": "amit-lc",
                    "total_submissions": 1,
                    "limit": int(request.url.params.get("limit", "20")),
                    "offset": int(request.url.params.get("offset", "0")),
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
                    "ranking": 999,
                    "total_solved": 80,
                    "easy_solved": 40,
                    "medium_solved": 30,
                    "hard_solved": 10,
                    "accepted_submissions": 95,
                    "total_submissions": 120,
                    "acceptance_rate": 79.17,
                    "last_synced_at": "2026-12-19T10:05:00Z",
                },
            )
        coverage = {
            "github": {
                "connected": True,
                "synced": True,
                "coverage_start": "2026-12-01",
                "coverage_end": "2026-12-19",
                "history_complete": True,
            },
            "leetcode": {
                "connected": True,
                "synced": True,
                "coverage_start": "2026-12-18",
                "coverage_end": "2026-12-19",
                "history_complete": False,
                "limitation": "LeetCode recentSubmissionList exposes ~20 recent records.",
            },
        }
        summary = {
            "github_total": 4,
            "leetcode_total": 2,
            "total_activity": 6,
            "active_days": 1,
            "github_only_days": 0,
            "leetcode_only_days": 0,
            "both_days": 1,
            "average_per_active_day": 6.0,
            "most_active_date": "2026-12-19",
            "most_active_count": 6,
        }
        streaks = {
            "current_streak": 2,
            "longest_streak": 5,
            "github_longest_streak": 4,
            "leetcode_longest_streak": 2,
            "total_active_days": 8,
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
                    "range": {
                        "start_date": request.url.params.get("start_date"),
                        "end_date": request.url.params.get("end_date"),
                    },
                    "summary": summary,
                    "days": [
                        {
                            "date": "2026-12-19",
                            "timezone": "Asia/Kolkata",
                            "github_count": 4,
                            "leetcode_count": 2,
                            "total_activity": 6,
                            "activity_type": "both",
                            "intensity": 3,
                        }
                    ],
                    "coverage": coverage,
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
                    "range": {"start_date": None, "end_date": None},
                    "summary": summary,
                    "streaks": streaks,
                    "coverage": coverage,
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
                    "streaks": streaks,
                    "coverage": coverage,
                },
            )
        return httpx.Response(404, json={"detail": f"Mock route not found: {path}"})

    return httpx.MockTransport(handler)


def _extract_payload(result: object) -> dict[str, object]:
    if isinstance(result, tuple):
        return result[1]
    return json.loads(result[0].text)  # type: ignore[index]


async def test_all_expected_tools_registered_and_execute() -> None:
    settings = MCPSettings(gitlee_api_base_url="http://mock-backend")
    server = create_mcp_server(
        client_factory=lambda: GitleeBackendClient(
            settings=settings, transport=_mock_success_transport()
        )
    )

    tools = await server.list_tools()
    tool_names = {tool.name for tool in tools}
    assert tool_names == EXPECTED_TOOLS
    assert "compare_developers" not in tool_names

    dev = _extract_payload(await server.call_tool("get_developer_profile", {"slug": "amit"}))
    assert dev["slug"] == "amit"
    assert dev["github_connected"] is True

    looked_up = _extract_payload(
        await server.call_tool("lookup_developer", {"provider": "leetcode", "username": "amit-lc"})
    )
    assert looked_up["slug"] == "amit"

    gh_prof = _extract_payload(
        await server.call_tool("get_github_profile", {"username": "amit-gh"})
    )
    assert gh_prof["public_repos"] == 12

    gh_act = _extract_payload(
        await server.call_tool("get_github_activity", {"username": "amit-gh", "limit": 5})
    )
    assert gh_act["total_events"] == 1
    assert "not the full GitHub contribution calendar" in str(gh_act["note"])

    lc_prof = _extract_payload(
        await server.call_tool("get_leetcode_profile", {"username": "amit-lc"})
    )
    assert lc_prof["total_solved"] == 80

    lc_subs = _extract_payload(
        await server.call_tool(
            "get_leetcode_submissions",
            {
                "username": "amit-lc",
                "limit": 10,
                "offset": 0,
                "difficulty": "easy",
                "status": "Accepted",
                "start_date": "2026-12-01",
                "end_date": "2026-12-19",
            },
        )
    )
    assert lc_subs["items"][0]["problem_title"] == "Two Sum"
    assert "recentSubmissionList" in str(lc_subs["limitation"])

    lc_stats = _extract_payload(
        await server.call_tool("get_leetcode_statistics", {"username": "amit-lc"})
    )
    assert lc_stats["acceptance_rate"] == 79.17

    cal = _extract_payload(
        await server.call_tool(
            "get_unified_activity",
            {"slug": "amit", "start_date": "2026-12-01", "end_date": "2026-12-19"},
        )
    )
    assert cal["days"][0]["activity_type"] == "both"
    assert cal["coverage"]["leetcode"]["history_complete"] is False

    summary = _extract_payload(await server.call_tool("get_activity_summary", {"slug": "amit"}))
    assert summary["summary"]["total_activity"] == 6

    streaks = _extract_payload(await server.call_tool("get_activity_streaks", {"slug": "amit"}))
    assert streaks["streaks"]["current_streak"] == 2
    assert streaks["streaks"]["based_on_recorded_activity"] is True


async def test_tool_input_validation_rejects_bad_arguments_before_backend_call() -> None:
    called = False

    def fail_if_called(_: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(500)

    settings = MCPSettings(gitlee_api_base_url="http://mock-backend")
    server = create_mcp_server(
        client_factory=lambda: GitleeBackendClient(
            settings=settings, transport=httpx.MockTransport(fail_if_called)
        )
    )

    invalid_invocations: list[tuple[str, dict[str, object]]] = [
        ("get_developer_profile", {"slug": "Bad_Slug!"}),
        ("lookup_developer", {"provider": "gitlab", "username": "amit"}),
        ("get_github_activity", {"username": "octocat", "limit": 101}),
        ("get_github_activity", {"username": "octocat", "limit": 0}),
        ("get_leetcode_submissions", {"username": "neal_wu", "offset": -1}),
        ("get_leetcode_submissions", {"username": "neal_wu", "difficulty": "Extreme"}),
        ("get_leetcode_submissions", {"username": "neal_wu", "start_date": "19-12-2026"}),
        (
            "get_unified_activity",
            {"slug": "amit", "start_date": "2026-12-20", "end_date": "2026-12-01"},
        ),
        (
            "get_activity_summary",
            {"slug": "amit", "start_date": "2020-01-01", "end_date": "2026-12-19"},
        ),
    ]

    for tool_name, args in invalid_invocations:
        with pytest.raises(ToolError):
            await server.call_tool(tool_name, args)

    assert called is False


@pytest.mark.parametrize(
    ("status_code", "expected_prefix"),
    [
        (404, "Not found:"),
        (422, "Invalid input:"),
        (429, "Rate limited:"),
        (500, "Backend error:"),
        (503, "Backend unavailable:"),
    ],
)
async def test_tools_propagate_backend_errors_as_tool_errors(
    status_code: int, expected_prefix: str
) -> None:
    def error_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code, json={"detail": f"Simulated {status_code}"})

    settings = MCPSettings(gitlee_api_base_url="http://mock-backend")
    server = create_mcp_server(
        client_factory=lambda: GitleeBackendClient(
            settings=settings, transport=httpx.MockTransport(error_handler)
        )
    )

    with pytest.raises(ToolError, match=expected_prefix):
        await server.call_tool("get_developer_profile", {"slug": "amit"})
