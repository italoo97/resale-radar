"""Tool MCP: register_listing."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from app.mcp import service


def register(server: MCPServer) -> None:
    @server.tool(
        name="register_listing",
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
        return service.register_listing(
            variation_id, site, url, title, image, target_price, enabled
        )
