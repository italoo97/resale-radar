"""Servidor MCP stdio — entrypoint de composição."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from app.mcp.tools import register_all

mcp = MCPServer(
    name="ofertas-catalog",
    instructions=(
        "Cadastro do catálogo de ofertas: product_class → variation → listing. "
        "Use register_* para criar e list_catalog para inspecionar. "
        "O scraper (próximo passo) só monitora listings registrados."
    ),
)
register_all(mcp)


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
