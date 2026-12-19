import logging
from collections.abc import Awaitable, Callable

from mcp.server.fastmcp.exceptions import ToolError

from app.client.backend_client import (
    BackendClientError,
    BackendConnectionError,
    BackendNotFoundError,
    BackendRateLimitError,
    BackendTimeoutError,
    BackendUnavailableError,
    BackendValidationError,
)

logger = logging.getLogger(__name__)


def map_client_error(tool_name: str, exc: Exception) -> ToolError:
    """Translate validation or backend client exceptions into structured MCP ToolError."""
    if isinstance(exc, ToolError):
        return exc
    if isinstance(exc, (ValueError, BackendValidationError)):
        return ToolError(f"Invalid input: {exc}")
    if isinstance(exc, BackendNotFoundError):
        return ToolError(f"Not found: {exc}")
    if isinstance(exc, BackendRateLimitError):
        return ToolError(f"Rate limited: {exc}")
    if isinstance(exc, BackendTimeoutError):
        return ToolError(f"Backend timeout: {exc}")
    if isinstance(exc, (BackendConnectionError, BackendUnavailableError)):
        return ToolError(f"Backend unavailable: {exc}")
    if isinstance(exc, BackendClientError):
        return ToolError(f"Backend error: {exc}")
    logger.exception("Unexpected error in MCP tool %s", tool_name)
    return ToolError(f"Unexpected MCP server error while executing {tool_name}.")


async def run_tool_call[T](tool_name: str, action: Callable[[], Awaitable[T]]) -> T:
    """Execute a validated MCP tool coroutine with centralized error mapping."""
    try:
        return await action()
    except Exception as exc:
        raise map_client_error(tool_name, exc) from exc
