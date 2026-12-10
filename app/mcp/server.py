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
            "Portal de Ofertas MCP para Grok e Claude/Cursor. "
            "Catálogo: register_product_class → register_variation → register_listing; "
            "list_catalog / list_deals / get_listing_history para leitura; "
            "run_hunt_once (guarded) e test_telegram para ops."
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
