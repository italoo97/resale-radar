"""Tool MCP: register_product_class."""
from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer

from app.mcp import service

TOOL_NAME = "register_product_class"


def register(server: MCPServer) -> None:
    @server.tool(
        name=TOOL_NAME,
        description="Cria uma classe de produto (ex.: PlayStation 5).",
    )
    def register_product_class(name: str) -> dict[str, Any]:
        """Registra product_class. Retorna {id, name}."""
        return service.register_product_class(name)
