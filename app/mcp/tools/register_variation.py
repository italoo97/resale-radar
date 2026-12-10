"""Tool MCP: register_variation."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from app.mcp import service


def register(server: MCPServer) -> None:
    @server.tool(
        name="register_variation",
        description="Cria variação dentro de uma classe (ex.: 1TB).",
    )
    def register_variation(class_id: int, name: str, gtin: str | None = None):
        """Registra variation ligada a class_id. gtin opcional."""
        return service.register_variation(class_id, name, gtin)
