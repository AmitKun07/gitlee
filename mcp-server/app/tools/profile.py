from collections.abc import Callable
from typing import Annotated

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from app.client.backend_client import GitleeBackendClient
from app.schemas.common import ProviderName, validate_provider_username, validate_slug
from app.schemas.profile import DeveloperProfileOutput
from app.tools._helpers import run_tool_call


def register_profile_tools(
    mcp: FastMCP,
    client_factory: Callable[[], GitleeBackendClient] = GitleeBackendClient,
) -> None:
    """Register unified developer profile MCP tools."""

    @mcp.tool(
        name="get_developer_profile",
        description=(
            "Retrieve a unified Gitlee developer profile by slug, including display name, "
            "timezone, connected GitHub/LeetCode accounts, statistics, and last sync timestamps."
        ),
    )
    async def get_developer_profile(
        slug: Annotated[
            str,
            Field(
                min_length=1,
                max_length=100,
                description="Gitlee developer profile slug (lowercase alphanumeric and hyphens).",
            ),
        ],
    ) -> DeveloperProfileOutput:
        async def _execute() -> DeveloperProfileOutput:
            clean_slug = validate_slug(slug)
            return await client_factory().get_developer_profile(clean_slug)

        return await run_tool_call("get_developer_profile", _execute)

    @mcp.tool(
        name="lookup_developer",
        description=(
            "Resolve a GitHub or LeetCode username to its linked Gitlee unified developer profile."
        ),
    )
    async def lookup_developer(
        provider: Annotated[
            ProviderName,
            Field(description="External provider name: 'github' or 'leetcode'."),
        ],
        username: Annotated[
            str,
            Field(
                min_length=1,
                max_length=100,
                description="Provider username to resolve.",
            ),
        ],
    ) -> DeveloperProfileOutput:
        async def _execute() -> DeveloperProfileOutput:
            clean_username = validate_provider_username(username, provider)
            return await client_factory().lookup_developer(provider, clean_username)

        return await run_tool_call("lookup_developer", _execute)
