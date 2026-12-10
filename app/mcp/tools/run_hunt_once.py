"""Tool MCP: run_hunt_once."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from app.mcp import ops


def register(server: MCPServer) -> None:
    @server.tool(
        name="run_hunt_once",
        description="Dispara um ciclo do scraper (guard: MCP_ALLOW_HUNT + confirm=true).",
    )
    def run_hunt_once(confirm: bool = False):
        """Ação custosa. Exige MCP_ALLOW_HUNT=1 e confirm=true."""
        return ops.run_hunt_once(confirm=confirm)
