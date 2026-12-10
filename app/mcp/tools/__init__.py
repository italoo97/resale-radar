"""Registro das tools MCP.

Nova tool: pasta `app/mcp/tools/<nome>/` com `handler.py` + `register.py`,
depois acrescente o nome em `TOOL_PACKAGES`.
"""
from __future__ import annotations

from importlib import import_module

from mcp.server.mcpserver import MCPServer

TOOL_PACKAGES = (
    "register_product_class",
    "register_variation",
    "register_listing",
    "list_catalog",
    "list_deals",
    "get_listing_history",
    "run_hunt_once",
    "test_telegram",
)


def register_all(server: MCPServer) -> None:
    for name in TOOL_PACKAGES:
        import_module(f"app.mcp.tools.{name}").register(server)
