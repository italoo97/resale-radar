"""Tool MCP: list_deals."""
from __future__ import annotations

from typing import Annotated

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult, ToolAnnotations

from app.mcp import ops
from app.mcp.contract import Format, render
from app.mcp.schemas import DealPage


def register(server: MCPServer) -> None:
    @server.tool(
        name="list_deals",
        title="Listar oportunidades",
        description=(
            "Deals mais recentes primeiro: preço de compra, motivo, preço normal/mínimo/de mercado "
            "e melhor canal de revenda (reais). only_sent=true traz só os alertados. "
            "format=toon|csv devolve o texto compacto (o JSON estruturado vem sempre)."
        ),
        annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
    )
    def list_deals(only_sent: bool = True, since_hours: int | None = None,
                   include_quotes: bool = False, limit: int = 50, cursor: str | None = None,
                   format: Format = "json") -> Annotated[CallToolResult, DealPage]:
        data = ops.list_deals(only_sent, since_hours, include_quotes, limit, cursor)
        return render(data, table_key="items", fmt=format)
