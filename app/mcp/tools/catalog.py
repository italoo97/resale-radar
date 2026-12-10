"""Tools MCP de catálogo (wrappers finos sobre service)."""
from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer

from app.mcp import service


def register(server: MCPServer) -> None:
    @server.tool(
        name="register_product_class",
        description="Cria uma classe de produto (ex.: PlayStation 5).",
    )
    def register_product_class(name: str) -> dict[str, Any]:
        """Registra product_class. Retorna {id, name}."""
        return service.register_product_class(name)

    @server.tool(
        name="register_variation",
        description="Cria variação dentro de uma classe (ex.: 1TB).",
    )
    def register_variation(
        class_id: int, name: str, gtin: str | None = None
    ) -> dict[str, Any]:
        """Registra variation ligada a class_id. gtin opcional."""
        return service.register_variation(class_id, name, gtin)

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
    ) -> dict[str, Any]:
        """Registra listing (URL por loja). URL deve ser única."""
        return service.register_listing(
            variation_id, site, url, title, image, target_price, enabled
        )

    @server.tool(
        name="list_catalog",
        description="Lista classes → variações → listings do catálogo.",
    )
    def list_catalog(class_id: int | None = None) -> dict[str, Any]:
        """Espelha o catálogo. Filtre por class_id se quiser uma família só."""
        return service.list_catalog(class_id)
