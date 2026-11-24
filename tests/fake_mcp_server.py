"""A tiny stdio MCP server used by the tests."""

from mcp.server.mcpserver import MCPServer

app = MCPServer("fake")


@app.tool()
def echo(text: str) -> str:
    """Echo the text back."""
    return f"echo:{text}"


@app.tool()
def boom() -> str:
    """Always fails."""
    raise ValueError("nope")


if __name__ == "__main__":
    app.run()
