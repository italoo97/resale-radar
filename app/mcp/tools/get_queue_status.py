"""Tool MCP: get_queue_status."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from app.mcp import service
from app.mcp.schemas import QueueOut


def register(server: MCPServer) -> None:
    @server.tool(
        name="get_queue_status",
        title="Status da fila de verificação",
        description=(
            "Quantas variações ativas existem, quantas nunca foram verificadas, quantas estão "
            "atrasadas (due_now), falhando ou sem estoque, quantas foram desligadas por erro, "
            "e a estimativa em minutos para zerar a fila. Use depois de um cadastro em lote."
        ),
        annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
    )
    def get_queue_status() -> QueueOut:
        return service.get_queue_status()
