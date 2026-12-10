"""Tool MCP: get_price_history."""
from __future__ import annotations

from typing import Annotated

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult, ToolAnnotations

from app.mcp import ops
from app.mcp.contract import Format, render
from app.mcp.schemas import PriceHistoryOut


def register(server: MCPServer) -> None:
    @server.tool(
        name="get_price_history",
        title="Histórico e análise de preço",
        description=(
            "Histórico de preço de uma variação (mais novo primeiro) e a análise do preço atual: "
            "verdict = historic_low | below_normal | below_market | target_price | normal | "
            "fake_promo (caiu vs o último preço mas está no normal) | insufficient_history. "
            "Traz preço normal (mediana da janela), mínimo e de mercado (outras lojas), em reais."
        ),
        annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
    )
    def get_price_history(variation_id: int, days: int = 90, limit: int = 200,
                          format: Format = "json") -> Annotated[CallToolResult, PriceHistoryOut]:
        data = ops.get_price_history(variation_id, days, limit)
        return render(data, table_key="items", fmt=format)
