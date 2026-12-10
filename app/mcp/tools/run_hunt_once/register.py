"""Registro MCP da tool run_hunt_once."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from .handler import handle

TOOL_NAME = "run_hunt_once"


def register(server: MCPServer) -> None:
    @server.tool(
        name=TOOL_NAME,
        description="Dispara um ciclo do scraper (guard: MCP_ALLOW_HUNT + confirm=true).",
    )
    def run_hunt_once(confirm: bool = False):
        """Ação custosa. Exige MCP_ALLOW_HUNT=1 e confirm=true."""
        return handle(confirm)
