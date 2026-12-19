from collections.abc import Callable
from typing import Annotated

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from app.client.backend_client import GitleeBackendClient
from app.schemas.activity import (
    ActivityStreaksOutput,
    ActivitySummaryOutput,
    UnifiedActivityOutput,
)
from app.schemas.common import validate_date_range, validate_slug
from app.tools._helpers import run_tool_call


def register_activity_tools(
    mcp: FastMCP,
    client_factory: Callable[[], GitleeBackendClient] = GitleeBackendClient,
) -> None:
    """Register unified GitHub + LeetCode activity calendar, summary, and streak MCP tools."""

    @mcp.tool(
        name="get_unified_activity",
        description=(
            "Retrieve a developer's unified GitHub + LeetCode daily contribution calendar, "
            "including timezone, daily counts, activity_type (none/github/leetcode/both), "
            "intensity (0-4), range summary, and provider historical coverage metadata."
        ),
    )
    async def get_unified_activity(
        slug: Annotated[
            str,
            Field(min_length=1, max_length=100, description="Gitlee developer slug."),
        ],
        start_date: Annotated[
            str | None,
            Field(default=None, description="Optional inclusive start date (YYYY-MM-DD)."),
        ] = None,
        end_date: Annotated[
            str | None,
            Field(default=None, description="Optional inclusive end date (YYYY-MM-DD)."),
        ] = None,
    ) -> UnifiedActivityOutput:
        async def _execute() -> UnifiedActivityOutput:
            clean_slug = validate_slug(slug)
            parsed_start, parsed_end = validate_date_range(start_date, end_date)
            return await client_factory().get_activity_calendar(
                clean_slug, start_date=parsed_start, end_date=parsed_end
            )

        return await run_tool_call("get_unified_activity", _execute)

    @mcp.tool(
        name="get_activity_summary",
        description=(
            "Retrieve unified activity analytics for a Gitlee developer, including platform "
            "totals, active/platform-only/both-platform days, average activity, most active day, "
            "streaks, and provider historical coverage metadata."
        ),
    )
    async def get_activity_summary(
        slug: Annotated[
            str,
            Field(min_length=1, max_length=100, description="Gitlee developer slug."),
        ],
        start_date: Annotated[
            str | None,
            Field(default=None, description="Optional inclusive start date (YYYY-MM-DD)."),
        ] = None,
        end_date: Annotated[
            str | None,
            Field(default=None, description="Optional inclusive end date (YYYY-MM-DD)."),
        ] = None,
    ) -> ActivitySummaryOutput:
        async def _execute() -> ActivitySummaryOutput:
            clean_slug = validate_slug(slug)
            parsed_start, parsed_end = validate_date_range(start_date, end_date)
            return await client_factory().get_activity_summary(
                clean_slug, start_date=parsed_start, end_date=parsed_end
            )

        return await run_tool_call("get_activity_summary", _execute)

    @mcp.tool(
        name="get_activity_streaks",
        description=(
            "Retrieve local-timezone activity streak metrics (current streak, longest streak, "
            "platform streaks, last active date) alongside provider coverage limitations."
        ),
    )
    async def get_activity_streaks(
        slug: Annotated[
            str,
            Field(min_length=1, max_length=100, description="Gitlee developer slug."),
        ],
    ) -> ActivityStreaksOutput:
        async def _execute() -> ActivityStreaksOutput:
            clean_slug = validate_slug(slug)
            return await client_factory().get_activity_streaks(clean_slug)

        return await run_tool_call("get_activity_streaks", _execute)
