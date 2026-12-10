"""Tool MCP: list_catalog."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from app.mcp import service
from app.mcp.schemas import CatalogPage


def register(server: MCPServer) -> None:
    @server.tool(
        name="list_catalog",
        title="Listar catálogo",
        description="Produtos com suas variações (loja, link, último preço). Paginado por produto.",
        annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
    )
    def list_catalog(product_id: int | None = None, limit: int = 50,
                     cursor: str | None = None) -> CatalogPage:
        return service.list_catalog(product_id, limit, cursor)
