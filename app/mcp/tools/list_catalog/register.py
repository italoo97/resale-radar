"""Registro MCP da tool list_catalog."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from .handler import handle

TOOL_NAME = "list_catalog"


def register(server: MCPServer) -> None:
    @server.tool(
        name=TOOL_NAME,
        description="Lista classes → variações → listings do catálogo.",
    )
    def list_catalog(class_id: int | None = None):
        """Espelha o catálogo. Filtre por class_id se quiser uma família só."""
        return handle(class_id)
