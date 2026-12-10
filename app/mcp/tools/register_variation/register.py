"""Registro MCP da tool register_variation."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from .handler import handle

TOOL_NAME = "register_variation"


def register(server: MCPServer) -> None:
    @server.tool(
        name=TOOL_NAME,
        description="Cria variação dentro de uma classe (ex.: 1TB).",
    )
    def register_variation(class_id: int, name: str, gtin: str | None = None):
        """Registra variation ligada a class_id. gtin opcional."""
        return handle(class_id, name, gtin)
