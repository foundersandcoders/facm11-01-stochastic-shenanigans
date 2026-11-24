"""MCP integrations, discovered automatically.

To add one, drop a module in this package that defines `server()` returning an
`MCPServer` (or None when it isn't configured). Nothing else needs editing.
"""

import importlib
import pkgutil

from harness.mcp.base import MCPServer, MCPToolbox

__all__ = ["MCPServer", "MCPToolbox", "discover", "build_toolbox"]

_NOT_INTEGRATIONS = {"base"}


def discover():
    """Return the configured MCPServers from every integration module."""
    servers = []
    for info in pkgutil.iter_modules(__path__):
        if info.name in _NOT_INTEGRATIONS:
            continue
        module = importlib.import_module(f"{__name__}.{info.name}")
        server = module.server() if hasattr(module, "server") else None
        if server is not None:
            servers.append(server)
    return servers


def build_toolbox():
    """Start a toolbox over all configured servers, or None if there are none."""
    servers = discover()
    return MCPToolbox(servers).start() if servers else None
