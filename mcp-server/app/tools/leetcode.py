from collections.abc import Callable
from typing import Annotated

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from app.client.backend_client import GitleeBackendClient
from app.schemas.common import validate_date_range, validate_provider_username
from app.schemas.leetcode import (
    LeetCodeProfileOutput,
    LeetCodeStatisticsOutput,
    LeetCodeSubmissionsOutput,
)
from app.tools._helpers import run_tool_call

ALLOWED_DIFFICULTIES = {"easy": "Easy", "medium": "Medium", "hard": "Hard"}


def register_leetcode_tools(
    mcp: FastMCP,
    client_factory: Callable[[], GitleeBackendClient] = GitleeBackendClient,
) -> None:
    """Register LeetCode profile, submissions, and statistics MCP tools."""

    @mcp.tool(
        name="get_leetcode_profile",
        description=(
            "Retrieve a persisted LeetCode profile (username, display name, avatar, ranking, "
            "country, problem solved counts, and last sync timestamp) from Gitlee."
        ),
    )
    async def get_leetcode_profile(
        username: Annotated[
            str,
            Field(min_length=1, max_length=100, description="LeetCode username."),
        ],
    ) -> LeetCodeProfileOutput:
        async def _execute() -> LeetCodeProfileOutput:
            clean_username = validate_provider_username(username, "leetcode")
            return await client_factory().get_leetcode_profile(clean_username)

        return await run_tool_call("get_leetcode_profile", _execute)

    @mcp.tool(
        name="get_leetcode_submissions",
        description=(
            "Retrieve persisted LeetCode submissions with optional pagination and filters. "
            "Note: synced submissions come from LeetCode's bounded recentSubmissionList (~20 "
            "recent items) and do not represent complete lifetime submission history."
        ),
    )
    async def get_leetcode_submissions(
        username: Annotated[
            str,
            Field(min_length=1, max_length=100, description="LeetCode username."),
        ],
        limit: Annotated[
            int,
            Field(
                default=20,
                ge=1,
                le=100,
                description="Maximum submissions to return per page (1-100).",
            ),
        ] = 20,
        offset: Annotated[
            int,
            Field(default=0, ge=0, description="Zero-based pagination offset (>= 0)."),
        ] = 0,
        difficulty: Annotated[
            str | None,
            Field(
                default=None,
                max_length=16,
                description="Optional problem difficulty filter: Easy, Medium, or Hard.",
            ),
        ] = None,
        status: Annotated[
            str | None,
            Field(
                default=None,
                max_length=64,
                description="Optional submission status filter (e.g., Accepted, Wrong Answer).",
            ),
        ] = None,
        start_date: Annotated[
            str | None,
            Field(default=None, description="Optional inclusive UTC start date (YYYY-MM-DD)."),
        ] = None,
        end_date: Annotated[
            str | None,
            Field(default=None, description="Optional inclusive UTC end date (YYYY-MM-DD)."),
        ] = None,
    ) -> LeetCodeSubmissionsOutput:
        async def _execute() -> LeetCodeSubmissionsOutput:
            clean_username = validate_provider_username(username, "leetcode")
            normalized_diff: str | None = None
            if difficulty is not None:
                diff_key = difficulty.strip().lower()
                if diff_key not in ALLOWED_DIFFICULTIES:
                    raise ValueError("difficulty must be one of: Easy, Medium, Hard")
                normalized_diff = ALLOWED_DIFFICULTIES[diff_key]

            clean_status: str | None = None
            if status is not None:
                clean_status = status.strip()
                if not clean_status:
                    raise ValueError("status filter must not be empty when provided")

            parsed_start, parsed_end = validate_date_range(start_date, end_date)
            return await client_factory().get_leetcode_submissions(
                clean_username,
                limit=limit,
                offset=offset,
                difficulty=normalized_diff,
                status=clean_status,
                start_date=parsed_start,
                end_date=parsed_end,
            )

        return await run_tool_call("get_leetcode_submissions", _execute)

    @mcp.tool(
        name="get_leetcode_statistics",
        description=(
            "Retrieve persisted LeetCode solved problem statistics (total, easy, medium, hard, "
            "ranking, and acceptance rate) from Gitlee."
        ),
    )
    async def get_leetcode_statistics(
        username: Annotated[
            str,
            Field(min_length=1, max_length=100, description="LeetCode username."),
        ],
    ) -> LeetCodeStatisticsOutput:
        async def _execute() -> LeetCodeStatisticsOutput:
            clean_username = validate_provider_username(username, "leetcode")
            return await client_factory().get_leetcode_statistics(clean_username)

        return await run_tool_call("get_leetcode_statistics", _execute)
