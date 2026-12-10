"""Registro das tools MCP no servidor."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from . import catalog


def register_all(server: MCPServer) -> None:
    catalog.register(server)
