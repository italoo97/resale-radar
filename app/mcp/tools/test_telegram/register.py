"""Registro MCP da tool test_telegram."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from .handler import handle

TOOL_NAME = "test_telegram"


def register(server: MCPServer) -> None:
    @server.tool(
        name=TOOL_NAME,
        description="Envia mensagem de teste no Telegram (direto ou via Worker).",
    )
    def test_telegram():
        """Smoke do canal de alertas."""
        return handle()
