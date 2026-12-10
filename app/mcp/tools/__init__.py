"""Registro das tools MCP via descoberta automática.

Nova tool: arquivo `app/mcp/tools/<nome>.py` com `register(server)`.
(Ou pasta-pacote com `register` no `__init__.py` quando crescer.)
"""
from __future__ import annotations

import pkgutil
from importlib import import_module

from mcp.server.mcpserver import MCPServer


def register_all(server: MCPServer) -> None:
    for mod in pkgutil.iter_modules(__path__):
        module = import_module(f"{__name__}.{mod.name}")
        register = getattr(module, "register", None)
        if callable(register):
            register(server)
