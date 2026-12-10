"""Mountable Streamable HTTP MCP app (Grok / remote) for the Fly API process."""
from __future__ import annotations

import logging
import os
from typing import Any

from starlette.applications import Starlette
from starlette.middleware import Middleware

from app.mcp.http_auth import PortalTokenASGIMiddleware
from app.mcp.server import mcp

log = logging.getLogger(__name__)

# Path "/" because FastAPI mounts this ASGI app at "/mcp".
# host != loopback → no localhost-only DNS rebinding lock.
# stateless_http → ok for a single Fly machine + remote Grok clients.
_mcp_asgi: Any | None = None


def mcp_http_enabled() -> bool:
    raw = os.getenv("MCP_HTTP", "1").strip().lower()
    return raw in ("1", "true", "yes", "on")


def build_mcp_http_app() -> Any:
    """Create (once) streamable-http ASGI app wrapped with portal token auth.

    Lifespan/session_manager is owned by ``app.api.app`` lifespan — do not
    attach a second ``session_manager.run()`` here.
    """
    global _mcp_asgi
    if _mcp_asgi is not None:
        return _mcp_asgi

    inner = mcp.streamable_http_app(
        streamable_http_path="/",
        host="0.0.0.0",
        stateless_http=True,
    )
    _mcp_asgi = Starlette(
        routes=inner.routes,
        middleware=[Middleware(PortalTokenASGIMiddleware)],
    )
    log.info("MCP streamable-http ready at mount /mcp (auth: Bearer or X-Token)")
    return _mcp_asgi
