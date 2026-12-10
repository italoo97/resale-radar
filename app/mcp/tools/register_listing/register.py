"""Registro MCP da tool register_listing."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from .handler import handle

TOOL_NAME = "register_listing"


def register(server: MCPServer) -> None:
    @server.tool(
        name=TOOL_NAME,
        description="Cadastra URL/loja a monitorar para uma variação (Amazon, Extra, ML...).",
    )
    def register_listing(
        variation_id: int,
        site: str,
        url: str,
        title: str,
        image: str | None = None,
        target_price: float | None = None,
        enabled: bool = True,
    ):
        """Registra listing (URL por loja). URL deve ser única."""
        return handle(
            variation_id, site, url, title, image, target_price, enabled
        )
