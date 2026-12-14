"""Tool MCP: bulk_register_variations."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from app.mcp import service
from app.mcp.schemas import BulkItem, BulkOut


def register(server: MCPServer) -> None:
    @server.tool(
        name="bulk_register_variations",
        title="Cadastrar variações em lote",
        description=(
            "Cadastra até 50 variações por chamada. Cada item: product (nome do produto, criado "
            "se não existir), name (variação), url (página pública http(s) da loja) e, opcionais, "
            "title, gtin, target_price em reais. Devolve um resultado por item (ok, variation_id, "
            "created ou error{code,message}); um item com erro não derruba os outros. Idempotente "
            "pela URL. Variações novas entram na frente da fila de verificação (checadas em até "
            "~5 min); acompanhe com get_queue_status. Para mais de 50 itens, chame em lotes."
        ),
        annotations=ToolAnnotations(idempotent_hint=True, destructive_hint=False, open_world_hint=False),
    )
    def bulk_register_variations(items: list[BulkItem]) -> BulkOut:
        return service.bulk_register_variations(items)
