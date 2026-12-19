from collections.abc import Callable
from typing import Annotated

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from app.client.backend_client import GitleeBackendClient
from app.schemas.common import validate_provider_username
from app.schemas.github import GitHubActivityOutput, GitHubProfileOutput
from app.tools._helpers import run_tool_call


def register_github_tools(
    mcp: FastMCP,
    client_factory: Callable[[], GitleeBackendClient] = GitleeBackendClient,
) -> None:
    """Register GitHub profile and public activity MCP tools."""

    @mcp.tool(
        name="get_github_profile",
        description=(
            "Retrieve a persisted GitHub developer profile (username, display name, avatar, bio, "
            "public repos, followers, following, and last sync timestamp) from Gitlee."
        ),
    )
    async def get_github_profile(
        username: Annotated[
            str,
            Field(min_length=1, max_length=100, description="GitHub username."),
        ],
    ) -> GitHubProfileOutput:
        async def _execute() -> GitHubProfileOutput:
            clean_username = validate_provider_username(username, "github")
            return await client_factory().get_github_profile(clean_username)

        return await run_tool_call("get_github_profile", _execute)

    @mcp.tool(
        name="get_github_activity",
        description=(
            "Retrieve recent persisted public GitHub repository events (push commits, PRs, repo "
            "events). Represents recent public event stream only, not full contribution calendar."
        ),
    )
    async def get_github_activity(
        username: Annotated[
            str,
            Field(min_length=1, max_length=100, description="GitHub username."),
        ],
        limit: Annotated[
            int,
            Field(
                default=30,
                ge=1,
                le=100,
                description="Maximum number of recent public events to return (1-100).",
            ),
        ] = 30,
    ) -> GitHubActivityOutput:
        async def _execute() -> GitHubActivityOutput:
            clean_username = validate_provider_username(username, "github")
            return await client_factory().get_github_activity(clean_username, limit=limit)

        return await run_tool_call("get_github_activity", _execute)
