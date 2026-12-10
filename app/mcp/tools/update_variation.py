"""Tool MCP: update_variation."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from app.mcp import service
from app.mcp.schemas import VariationWriteOut


def register(server: MCPServer) -> None:
    @server.tool(
        name="update_variation",
        title="Alterar variação",
        description=(
            "Altera preço-alvo (reais), liga/desliga o monitoramento (enabled) ou arquiva "
            "(archived=true tira do ciclo sem apagar o histórico). Campos omitidos não mudam."
        ),
        annotations=ToolAnnotations(idempotent_hint=True, destructive_hint=False, open_world_hint=False),
    )
    def update_variation(variation_id: int, target_price: float | None = None,
                         clear_target_price: bool = False, enabled: bool | None = None,
                         archived: bool | None = None) -> VariationWriteOut:
        return service.update_variation(variation_id, target_price, clear_target_price, enabled, archived)
