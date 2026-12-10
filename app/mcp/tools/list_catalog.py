"""Tool MCP: list_catalog."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from app.mcp import service


def register(server: MCPServer) -> None:
    @server.tool(
        name="list_catalog",
        description="Lista classes → variações → listings do catálogo.",
    )
    def list_catalog(class_id: int | None = None):
        """Espelha o catálogo. Filtre por class_id se quiser uma família só."""
        return service.list_catalog(class_id)
