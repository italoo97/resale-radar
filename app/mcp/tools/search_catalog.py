"""Tool MCP: search_catalog."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from app.mcp import service
from app.mcp.schemas import VariationPage


def register(server: MCPServer) -> None:
    @server.tool(
        name="search_catalog",
        title="Buscar variações",
        description=(
            "Busca variações por texto (produto/variação/título), GTIN, URL exata ou loja (domínio). "
            "Paginada: passe o next_cursor recebido para a próxima página. Preços em reais."
        ),
        annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
    )
    def search_catalog(q: str | None = None, gtin: str | None = None, url: str | None = None,
                       store: str | None = None, include_archived: bool = False,
                       limit: int = 50, cursor: str | None = None) -> VariationPage:
        return service.search_catalog(q, gtin, url, store, include_archived, limit, cursor)
