import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from mcp.server.fastmcp import FastMCP

from app.client.backend_client import GitleeBackendClient
from app.config import get_mcp_settings
from app.logging import configure_stderr_logging
from app.tools.activity import register_activity_tools
from app.tools.analytics import register_analytics_tools
from app.tools.comparison import register_comparison_tools
from app.tools.github import register_github_tools
from app.tools.health import register_health_tools
from app.tools.leetcode import register_leetcode_tools
from app.tools.profile import register_profile_tools

logger = logging.getLogger(__name__)


def create_mcp_server(
    client_factory: Callable[[], GitleeBackendClient] = GitleeBackendClient,
) -> FastMCP:
    """Create and configure the Gitlee FastMCP server instance with shared HTTP client."""
    settings = get_mcp_settings()
    configure_stderr_logging(settings.gitlee_mcp_log_level)

    shared_client = client_factory()

    def _get_client() -> GitleeBackendClient:
        return shared_client

    @asynccontextmanager
    async def _server_lifespan(_: FastMCP) -> AsyncIterator[None]:
        try:
            yield
        finally:
            await shared_client.aclose()

    mcp = FastMCP("gitlee", lifespan=_server_lifespan)
    register_health_tools(mcp, client_factory=_get_client)
    register_profile_tools(mcp, client_factory=_get_client)
    register_github_tools(mcp, client_factory=_get_client)
    register_leetcode_tools(mcp, client_factory=_get_client)
    register_activity_tools(mcp, client_factory=_get_client)
    register_comparison_tools(mcp)
    register_analytics_tools(mcp)

    logger.info("Initialized Gitlee MCP server targeting %s", shared_client.base_url)
    return mcp


def main() -> None:
    """Run the Gitlee MCP server over stdio transport."""
    server = create_mcp_server()
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
