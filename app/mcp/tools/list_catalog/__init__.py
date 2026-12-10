"""Tool MCP: list_catalog."""
from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer

from app.mcp import service

TOOL_NAME = "list_catalog"


def register(server: MCPServer) -> None:
    @server.tool(
        name=TOOL_NAME,
        description="Lista classes → variações → listings do catálogo.",
    )
    def list_catalog(class_id: int | None = None) -> dict[str, Any]:
        """Espelha o catálogo. Filtre por class_id se quiser uma família só."""
        return service.list_catalog(class_id)
