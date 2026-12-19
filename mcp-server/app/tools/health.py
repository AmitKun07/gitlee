import logging
from collections.abc import Callable

from mcp.server.fastmcp import FastMCP

from app.client.backend_client import BackendClientError, GitleeBackendClient
from app.schemas.health import HealthToolOutput

logger = logging.getLogger(__name__)


def register_health_tools(
    mcp: FastMCP,
    client_factory: Callable[[], GitleeBackendClient] = GitleeBackendClient,
) -> None:
    """Register the gitlee_health MCP tool."""

    @mcp.tool(
        name="gitlee_health",
        description="Check the health of the Gitlee FastAPI backend and its dependencies.",
    )
    async def gitlee_health() -> HealthToolOutput:
        """Call the FastAPI /api/v1/health endpoint and return validated status details."""
        client = client_factory()
        try:
            health = await client.get_health()
            return HealthToolOutput(
                reachable=True,
                backend_url=client.base_url,
                health=health,
            )
        except BackendClientError as exc:
            logger.error("gitlee_health failed: %s", exc)
            return HealthToolOutput(
                reachable=False,
                backend_url=client.base_url,
                error=str(exc),
            )
