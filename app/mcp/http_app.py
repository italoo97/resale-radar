"""Mountable Streamable HTTP MCP app (Grok / remote) for the Fly API process."""
from __future__ import annotations

import logging
import os
from typing import Any

from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.routing import Route

from app.mcp.http_auth import XTokenToBearerASGIMiddleware
from app.mcp.oauth_provider import OfertasOAuthProvider, public_base_url
from app.mcp.oauth_routes import build_auth_settings, build_oauth_starlette_routes
from app.mcp.server import mcp
from app.mcp.token_verifier import CombinedTokenVerifier

log = logging.getLogger(__name__)

# Path "/" because FastAPI mounts this ASGI app at "/mcp".
# host != loopback → no localhost-only DNS rebinding lock.
# stateless_http → ok for a single Fly machine + remote Grok clients.
_mcp_asgi: Any | None = None
_oauth_provider: OfertasOAuthProvider | None = None
_auth_settings: Any | None = None


def mcp_http_enabled() -> bool:
    raw = os.getenv("MCP_HTTP", "1").strip().lower()
    return raw in ("1", "true", "yes", "on")


def get_oauth_provider() -> OfertasOAuthProvider:
    global _oauth_provider
    if _oauth_provider is None:
        _oauth_provider = OfertasOAuthProvider(server_url=public_base_url())
    return _oauth_provider


def get_auth_settings():
    global _auth_settings
    if _auth_settings is None:
        _auth_settings = build_auth_settings(public_base_url())
    return _auth_settings


def oauth_root_routes():
    """AS + login + protected-resource metadata for the FastAPI root (not under /mcp)."""
    return build_oauth_starlette_routes(get_oauth_provider(), get_auth_settings())


def build_mcp_http_app() -> Any:
    """Create (once) streamable-http ASGI app with OAuth Bearer verification.

    Lifespan/session_manager is owned by ``app.api.app`` lifespan — do not
    attach a second ``session_manager.run()`` here.

    OAuth authorize/token/register/.well-known live on the FastAPI root via
    ``oauth_root_routes()`` so RFC 8414/9728 paths are not nested under /mcp.
    """
    global _mcp_asgi
    if _mcp_asgi is not None:
        return _mcp_asgi

    auth = get_auth_settings()
    provider = get_oauth_provider()
    verifier = CombinedTokenVerifier(
        provider, resource=str(auth.resource_server_url) if auth.resource_server_url else None
    )

    # Configure the shared MCPServer for RS-mode verification (AS routes elsewhere).
    mcp.settings = mcp.settings.model_copy(update={"auth": auth})
    mcp._token_verifier = verifier
    mcp._auth_server_provider = None

    inner = mcp.streamable_http_app(
        streamable_http_path="/",
        host="0.0.0.0",
        stateless_http=True,
    )
    # Drop /.well-known routes nested under the /mcp mount (registered on FastAPI root).
    filtered = [
        r
        for r in inner.routes
        if not (isinstance(r, Route) and "/.well-known/" in (r.path or ""))
    ]
    _mcp_asgi = Starlette(
        routes=filtered,
        middleware=[Middleware(XTokenToBearerASGIMiddleware), *list(inner.user_middleware)],
    )
    log.info(
        "MCP streamable-http ready at /mcp (OAuth Bearer + optional static MCP_CLIENT_SECRET)"
    )
    return _mcp_asgi


def reset_mcp_http_for_tests() -> None:
    """Test helper — clear cached ASGI / provider (session_manager still once-per-process)."""
    global _mcp_asgi, _oauth_provider, _auth_settings
    _mcp_asgi = None
    _oauth_provider = None
    _auth_settings = None
