"""Tool MCP: register_product_class."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from app.mcp import service


def register(server: MCPServer) -> None:
    @server.tool(
        name="register_product_class",
        description="Cria uma classe de produto (ex.: PlayStation 5).",
    )
    def register_product_class(name: str):
        """Registra product_class. Retorna {id, name}."""
        return service.register_product_class(name)
