"""Registro MCP da tool list_deals."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from .handler import handle

TOOL_NAME = "list_deals"


def register(server: MCPServer) -> None:
    @server.tool(
        name=TOOL_NAME,
        description="Lista deals recentes (alertados por padrão).",
    )
    def list_deals(only_good: bool = True, limit: int = 50):
        """Deals do cache local (sync Supabase à parte)."""
        return handle(only_good, limit)
