"""Registro das tools MCP.

Para adicionar uma tool:
1. Crie `app/mcp/tools/<nome_da_tool>/__init__.py` com `register(server)`.
2. Inclua o módulo em `TOOL_PACKAGES` abaixo.
"""
from __future__ import annotations

from importlib import import_module

from mcp.server.mcpserver import MCPServer

# Ordem estável; cada item é o nome da pasta sob app.mcp.tools
TOOL_PACKAGES = (
    "register_product_class",
    "register_variation",
    "register_listing",
    "list_catalog",
)


def register_all(server: MCPServer) -> None:
    for name in TOOL_PACKAGES:
        mod = import_module(f"app.mcp.tools.{name}")
        mod.register(server)
