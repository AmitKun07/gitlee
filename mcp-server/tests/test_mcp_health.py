import json
import os
import sys
from pathlib import Path

import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from app.client.backend_client import GitleeBackendClient
from app.config import MCPSettings, get_mcp_settings
from app.server import create_mcp_server


def test_mcp_backend_url_env_configuration(monkeypatch) -> None:
    get_mcp_settings.cache_clear()
    monkeypatch.setenv("GITLEE_API_BASE_URL", "http://api.gitlee.local:9000")
    monkeypatch.setenv("GITLEE_API_TIMEOUT_SECONDS", "15.5")
    settings = get_mcp_settings()
    assert settings.gitlee_api_base_url == "http://api.gitlee.local:9000"
    assert settings.gitlee_api_timeout_seconds == 15.5
    get_mcp_settings.cache_clear()


async def test_gitlee_health_with_mock_backend() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/health"
        return httpx.Response(
            200,
            json={
                "status": "healthy",
                "service": "Gitlee API",
                "version": "0.1.0",
                "environment": "test",
                "checks": {
                    "database": {"status": "up", "detail": None},
                    "redis": {"status": "up", "detail": None},
                },
                "timestamp": "2026-12-19T00:00:00Z",
            },
        )

    transport = httpx.MockTransport(handler)
    settings = MCPSettings(gitlee_api_base_url="http://mock-backend")
    server = create_mcp_server(
        client_factory=lambda: GitleeBackendClient(settings=settings, transport=transport)
    )

    tools = await server.list_tools()
    assert "gitlee_health" in [tool.name for tool in tools]

    result = await server.call_tool("gitlee_health", {})
    payload = result[1] if isinstance(result, tuple) else json.loads(result[0].text)
    assert payload["reachable"] is True
    assert payload["health"]["status"] == "healthy"
    assert payload["health"]["service"] == "Gitlee API"
    assert payload["health"]["checks"]["database"]["status"] == "up"


async def test_gitlee_health_handles_unreachable_backend() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    transport = httpx.MockTransport(handler)
    settings = MCPSettings(gitlee_api_base_url="http://unreachable-backend")
    server = create_mcp_server(
        client_factory=lambda: GitleeBackendClient(settings=settings, transport=transport)
    )

    result = await server.call_tool("gitlee_health", {})
    payload = result[1] if isinstance(result, tuple) else json.loads(result[0].text)
    assert payload["reachable"] is False
    assert payload["health"] is None
    assert "Unable to reach Gitlee API" in payload["error"]


async def test_mcp_stdio_client_initialization_and_health_tool() -> None:
    mcp_root = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env["GITLEE_API_BASE_URL"] = "http://127.0.0.1:59999"
    env["GITLEE_API_TIMEOUT_SECONDS"] = "0.5"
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
        assert "gitlee_health" in [tool.name for tool in tools_response.tools]

        tool_response = await session.call_tool("gitlee_health", {})
        text_content = tool_response.content[0].text
        parsed = json.loads(text_content)
        assert parsed["backend_url"] == "http://127.0.0.1:59999"
        assert parsed["reachable"] is False
        assert "Unable to reach Gitlee API" in parsed["error"]
