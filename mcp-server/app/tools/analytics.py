from mcp.server.fastmcp import FastMCP


def register_analytics_tools(mcp: FastMCP) -> None:
    """Reserved extension point for future analytics MCP tools."""
    _ = mcp
