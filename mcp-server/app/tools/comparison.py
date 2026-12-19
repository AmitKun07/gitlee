from mcp.server.fastmcp import FastMCP


def register_comparison_tools(mcp: FastMCP) -> None:
    """Reserved extension point for future comparison MCP tools."""
    _ = mcp
