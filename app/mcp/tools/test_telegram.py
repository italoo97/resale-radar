"""Tool MCP: test_telegram."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from app.mcp import ops
from app.mcp.schemas import TelegramOut


def register(server: MCPServer) -> None:
    @server.tool(
        name="test_telegram",
        title="Testar Telegram",
        description="Envia uma mensagem de teste no Telegram (direto ou via Worker).",
        annotations=ToolAnnotations(destructive_hint=False, idempotent_hint=False, open_world_hint=True),
    )
    def test_telegram() -> TelegramOut:
        return ops.test_telegram()
