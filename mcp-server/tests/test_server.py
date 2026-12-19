import asyncio
import json
import os
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

DEV_UUID = "11111111-1111-1111-1111-111111111111"


@asynccontextmanager
async def _local_mock_backend() -> AsyncIterator[str]:
    """Start an ephemeral loopback HTTP server mimicking FastAPI Gitlee endpoints."""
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
            "coverage_start": "2026-12-19",
            "coverage_end": "2026-12-19",
            "history_complete": False,
            "limitation": "LeetCode recentSubmissionList exposes a bounded recent window.",
        },
    }
    routes: dict[str, tuple[int, dict[str, object]]] = {
        "/api/v1/health": (
            200,
            {
                "status": "healthy",
                "service": "Gitlee API",
                "version": "0.1.0",
                "environment": "test",
                "checks": {"database": {"status": "up"}, "redis": {"status": "up"}},
                "timestamp": "2026-12-19T00:00:00Z",
            },
        ),
        "/api/v1/profiles/amit": (
            200,
            {
                "id": DEV_UUID,
                "slug": "amit",
                "display_name": "Amit Kumar",
                "timezone": "Asia/Kolkata",
                "github_connected": True,
                "leetcode_connected": False,
                "created_at": "2026-12-01T00:00:00Z",
                "updated_at": "2026-12-19T00:00:00Z",
            },
        ),
        "/api/v1/activity/amit/streaks": (
            200,
            {
                "developer": {
                    "slug": "amit",
                    "display_name": "Amit Kumar",
                    "timezone": "Asia/Kolkata",
                },
                "streaks": {
                    "current_streak": 3,
                    "longest_streak": 7,
                    "github_longest_streak": 7,
                    "leetcode_longest_streak": 2,
                    "total_active_days": 14,
                    "last_active_date": "2026-12-19",
                    "timezone": "Asia/Kolkata",
                    "based_on_recorded_activity": True,
                },
                "coverage": coverage,
            },
        ),
        "/api/v1/profiles/missing": (
            404,
            {"detail": "Developer profile 'missing' not found"},
        ),
    }

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            raw_head = await reader.readuntil(b"\r\n\r\n")
            first_line = raw_head.decode("ascii", errors="replace").split("\r\n", 1)[0]
            target = first_line.split(" ")[1].split("?")[0]
            status_code, payload = routes.get(
                target, (404, {"detail": f"Route {target} not found"})
            )
            body = json.dumps(payload).encode("utf-8")
            reason = "OK" if status_code == 200 else "Not Found"
            response = (
                f"HTTP/1.1 {status_code} {reason}\r\n"
                "Content-Type: application/json\r\n"
                f"Content-Length: {len(body)}\r\n"
                "Connection: close\r\n\r\n"
            ).encode("ascii") + body
            writer.write(response)
            await writer.drain()
        except Exception:
            pass
        finally:
            writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.close()
        await server.wait_closed()


async def test_mcp_stdio_full_tool_discovery_invocation_and_error_propagation() -> None:
    mcp_root = Path(__file__).resolve().parents[1]

    async with _local_mock_backend() as base_url:
        env = os.environ.copy()
        env["GITLEE_API_BASE_URL"] = base_url
        env["GITLEE_API_TIMEOUT_SECONDS"] = "5.0"
        env["PYTHONPATH"] = str(mcp_root)

        server_params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "app.server"],
            env=env,
            cwd=str(mcp_root),
        )

        async with (
            stdio_client(server_params) as (read_stream, write_stream),
            ClientSession(read_stream, write_stream) as session,
        ):
            init_result = await session.initialize()
            assert init_result.serverInfo.name == "gitlee"

            tools_response = await session.list_tools()
            tools_by_name = {tool.name: tool for tool in tools_response.tools}
            assert set(tools_by_name.keys()) == {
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
            for tool in tools_by_name.values():
                assert isinstance(tool.inputSchema, dict)
                assert tool.inputSchema.get("type") == "object"

            health_res = await session.call_tool("gitlee_health", {})
            assert health_res.isError is False
            health_json = json.loads(health_res.content[0].text)
            assert health_json["reachable"] is True
            assert health_json["health"]["status"] == "healthy"

            profile_res = await session.call_tool("get_developer_profile", {"slug": "amit"})
            assert profile_res.isError is False
            assert json.loads(profile_res.content[0].text)["slug"] == "amit"

            streaks_res = await session.call_tool("get_activity_streaks", {"slug": "amit"})
            assert streaks_res.isError is False
            assert json.loads(streaks_res.content[0].text)["streaks"]["longest_streak"] == 7

            missing_res = await session.call_tool("get_developer_profile", {"slug": "missing"})
            assert missing_res.isError is True
            assert "Not found" in missing_res.content[0].text

            invalid_res = await session.call_tool(
                "get_unified_activity",
                {"slug": "amit", "start_date": "2026-12-10", "end_date": "2026-12-01"},
            )
            assert invalid_res.isError is True
            assert "start_date" in invalid_res.content[0].text
