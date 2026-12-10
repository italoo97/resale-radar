"""Tool MCP: list_deals."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from app.mcp import ops


def register(server: MCPServer) -> None:
    @server.tool(
        name="list_deals",
        description="Lista deals recentes (alertados por padrão).",
    )
    def list_deals(only_good: bool = True, limit: int = 50):
        """Deals do cache local (sync Supabase à parte)."""
        return ops.list_deals(only_good=only_good, limit=limit)
