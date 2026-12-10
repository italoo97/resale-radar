"""Tool MCP: register_listing."""
from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer

from app.mcp import service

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
    ) -> dict[str, Any]:
        """Registra listing (URL por loja). URL deve ser única."""
        return service.register_listing(
            variation_id, site, url, title, image, target_price, enabled
        )
