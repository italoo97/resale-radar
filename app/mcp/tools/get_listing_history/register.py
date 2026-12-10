"""Registro MCP da tool get_listing_history."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from .handler import handle

TOOL_NAME = "get_listing_history"


def register(server: MCPServer) -> None:
    @server.tool(
        name=TOOL_NAME,
        description="Histórico de preços de um listing_id.",
    )
    def get_listing_history(listing_id: int):
        """Pontos (price, seen_at) do listing."""
        return handle(listing_id)
