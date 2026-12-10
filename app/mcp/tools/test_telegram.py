"""Tool MCP: test_telegram."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from app.mcp import ops


def register(server: MCPServer) -> None:
    @server.tool(
        name="test_telegram",
        description="Envia mensagem de teste no Telegram (direto ou via Worker).",
    )
    def test_telegram():
        """Smoke do canal de alertas."""
        return ops.test_telegram()
