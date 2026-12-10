"""Registro MCP da tool register_product_class."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from .handler import handle

TOOL_NAME = "register_product_class"


def register(server: MCPServer) -> None:
    @server.tool(
        name=TOOL_NAME,
        description="Cria uma classe de produto (ex.: PlayStation 5).",
    )
    def register_product_class(name: str):
        """Registra product_class. Retorna {id, name}."""
        return handle(name)
