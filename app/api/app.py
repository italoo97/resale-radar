"""API do portal. Rode: uvicorn app.api:app --host 0.0.0.0 --port 8000"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import config
from app.api.routes import deals, health, products, stats, webhook
from app.mcp.http_app import build_mcp_http_app, mcp_http_enabled, oauth_root_routes
from app.mcp.oauth_provider import oauth_login_secret
from app.mcp.server import mcp

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if mcp_http_enabled():
        build_mcp_http_app()
        async with mcp.session_manager.run():
            yield
    else:
        yield


app = FastAPI(title="Portal de Ofertas", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["*"],
)
app.include_router(health.router)
app.include_router(deals.router)
app.include_router(products.router)
app.include_router(stats.router)
app.include_router(webhook.router)

if mcp_http_enabled():
    for route in oauth_root_routes():
        app.router.routes.append(route)
    app.mount("/mcp", build_mcp_http_app())
    if not oauth_login_secret():
        log.warning(
            "MCP /mcp mounted but MCP_OAUTH_PASSWORD/PORTAL_TOKEN empty — OAuth login returns 503"
        )
