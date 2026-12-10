"""Tool MCP: run_hunt_once."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from app.mcp import ops
from app.mcp.schemas import HuntOut


def register(server: MCPServer) -> None:
    @server.tool(
        name="run_hunt_once",
        title="Rodar um ciclo agora",
        description=(
            "Dispara um ciclo completo (abre o navegador em todas as variações ativas). Custoso: "
            "exige MCP_ALLOW_HUNT=1 no servidor e confirm=true. Erro 'busy' se já houver ciclo."
        ),
        annotations=ToolAnnotations(destructive_hint=False, idempotent_hint=False, open_world_hint=True),
    )
    def run_hunt_once(confirm: bool = False) -> HuntOut:
        return ops.run_hunt_once(confirm=confirm)
