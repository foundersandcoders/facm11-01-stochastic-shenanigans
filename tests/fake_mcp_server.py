"""A tiny stdio MCP server used by the tests."""

import sys

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

app = MCPServer("fake")


@app.tool(annotations=ToolAnnotations(read_only_hint=True))
def echo(text: str) -> str:
    """Echo the text back."""
    return f"echo:{text}"


@app.tool()
def boom() -> str:
    """Always fails."""
    print("FAKE-SERVER-STDERR boom called", file=sys.stderr, flush=True)
    raise ValueError("nope")


if __name__ == "__main__":
    print("FAKE-SERVER-STDERR banner", file=sys.stderr, flush=True)
    app.run()
