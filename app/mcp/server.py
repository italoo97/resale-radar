"""Servidor MCP — stdio (Cursor/Claude) e streamable-http (Grok / remoto)."""
from __future__ import annotations

import argparse
import logging
import os

from mcp.server.mcpserver import MCPServer

from app.mcp.tools import register_all

log = logging.getLogger(__name__)


def create_server() -> MCPServer:
    server = MCPServer(
        name="ofertas",
        instructions=(
            "Monitor de preços. Modelo: produto → variação (uma loja + link + último preço) → "
            "histórico. Cadastro: register_product → register_variation (idempotentes). "
            "Leitura: search_catalog, list_catalog, list_deals e get_price_history (diz se o preço "
            "atual é baixo de verdade, mínima histórica, abaixo do mercado ou promoção falsa). "
            "Alteração: update_variation (alvo, ligar/desligar, arquivar). Em lote: bulk_register_variations (até 50 por chamada) e get_queue_status para acompanhar a verificação. "
            "Dinheiro em reais; datas ISO-8601 UTC; listas paginadas por next_cursor. "
            "Erros vêm como JSON {code, message, hint}: leia o hint e corrija a chamada."
        ),
    )
    register_all(server)
    return server


mcp = create_server()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="MCP ofertas (Grok + Claude/Cursor)")
    parser.add_argument(
        "--transport",
        choices=("stdio", "sse", "streamable-http"),
        default=os.getenv("MCP_TRANSPORT", "stdio"),
        help="stdio=local IDE; streamable-http=Grok/remoto",
    )
    parser.add_argument("--host", default=os.getenv("MCP_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("MCP_PORT", "8765")))
    parser.add_argument(
        "--path",
        default=os.getenv("MCP_PATH", "/mcp"),
        help="Path HTTP (streamable-http), default /mcp",
    )
    args = parser.parse_args(argv)

    if args.transport != "stdio" and args.host not in ("127.0.0.1", "localhost", "::1"):
        log.warning(
            "MCP HTTP em host não-loopback (%s): exponha só atrás do Cloudflare Access "
            "(service token). Nunca use 0.0.0.0 sem Access.",
            args.host,
        )

    if args.transport == "stdio":
        mcp.run(transport="stdio")
    elif args.transport == "sse":
        mcp.run(transport="sse", host=args.host, port=args.port)
    else:
        mcp.run(
            transport="streamable-http",
            host=args.host,
            port=args.port,
            streamable_http_path=args.path,
        )


if __name__ == "__main__":
    main()
