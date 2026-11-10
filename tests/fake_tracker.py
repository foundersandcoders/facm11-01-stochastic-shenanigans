"""A tiny stdio MCP server standing in for Jira/Linear in tests."""

from mcp.server.mcpserver import MCPServer
from mcp_types import ToolAnnotations

server = MCPServer("fake-tracker")


@server.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_issue(key: str) -> str:
    """Fetch an issue by key."""
    return f"{key}: Users can reset their password via email link. Link expires in 1 hour."


@server.tool()
def add_comment(key: str, body: str) -> str:
    """Add a comment (a write; must be hidden by default)."""
    return "commented"


if __name__ == "__main__":
    server.run("stdio")
