"""Tool MCP: register_product."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from app.mcp import service
from app.mcp.schemas import ProductOut


def register(server: MCPServer) -> None:
    @server.tool(
        name="register_product",
        title="Cadastrar produto",
        description=(
            "Cria o produto principal (ex.: 'iPhone 15'). Idempotente: se já existir um com o "
            "mesmo nome (ignorando maiúsculas/acentos), devolve o existente com created=false."
        ),
        annotations=ToolAnnotations(idempotent_hint=True, destructive_hint=False, open_world_hint=False),
    )
    def register_product(name: str) -> ProductOut:
        return service.register_product(name)
