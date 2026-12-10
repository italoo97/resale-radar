"""Tool MCP: get_listing_history."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from app.mcp import ops


def register(server: MCPServer) -> None:
    @server.tool(
        name="get_listing_history",
        description="Histórico de preços de um listing_id.",
    )
    def get_listing_history(listing_id: int):
        """Pontos (price, seen_at) do listing."""
        return ops.get_listing_history(listing_id)
