"""Tool MCP: register_variation."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from app.mcp import service
from app.mcp.schemas import VariationWriteOut


def register(server: MCPServer) -> None:
    @server.tool(
        name="register_variation",
        title="Cadastrar variação (link monitorado)",
        description=(
            "Cadastra uma variação de um produto numa loja: nome da variação (ex.: '128GB Preto'), "
            "URL pública http(s) da página do produto, GTIN/EAN opcional e preço-alvo opcional em "
            "reais. A loja é inferida pelo domínio. Idempotente pela URL: se já existir, devolve a "
            "existente com created=false."
        ),
        annotations=ToolAnnotations(idempotent_hint=True, destructive_hint=False, open_world_hint=False),
    )
    def register_variation(product_id: int, name: str, url: str, title: str | None = None,
                           gtin: str | None = None, target_price: float | None = None,
                           enabled: bool = True) -> VariationWriteOut:
        return service.register_variation(product_id, name, url, title, gtin, target_price, enabled)
