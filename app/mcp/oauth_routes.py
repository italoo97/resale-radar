"""Mount MCP OAuth AS + login + protected-resource metadata on the FastAPI root."""
from __future__ import annotations

import logging

from pydantic import AnyHttpUrl
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import BaseRoute, Route

from mcp.server.auth.routes import create_auth_routes, create_protected_resource_routes
from mcp.server.auth.settings import AuthSettings, ClientRegistrationOptions, RevocationOptions

from app.mcp.oauth_provider import MCP_SCOPE, OfertasOAuthProvider

log = logging.getLogger(__name__)


def build_auth_settings(base_url: str) -> AuthSettings:
    issuer = AnyHttpUrl(base_url.rstrip("/"))
    resource = AnyHttpUrl(f"{base_url.rstrip('/')}/mcp")
    return AuthSettings(
        issuer_url=issuer,
        resource_server_url=resource,
        required_scopes=[MCP_SCOPE],
        validate_token_resource=False,  # static bearer + optional resource on OAuth tokens
        client_registration_options=ClientRegistrationOptions(
            enabled=True,
            valid_scopes=[MCP_SCOPE],
            default_scopes=[MCP_SCOPE],
        ),
        revocation_options=RevocationOptions(enabled=True),
    )


def build_oauth_starlette_routes(
    provider: OfertasOAuthProvider, auth: AuthSettings
) -> list[BaseRoute]:
    routes: list[BaseRoute] = list(
        create_auth_routes(
            provider=provider,
            issuer_url=auth.issuer_url,
            service_documentation_url=auth.service_documentation_url,
            client_registration_options=auth.client_registration_options,
            revocation_options=auth.revocation_options,
        )
    )
    assert auth.resource_server_url is not None
    routes.extend(
        create_protected_resource_routes(
            resource_url=auth.resource_server_url,
            authorization_servers=[auth.issuer_url],
            scopes_supported=auth.required_scopes,
            resource_name="ofertas-mcp",
        )
    )

    async def login_get(request: Request) -> Response:
        state = request.query_params.get("state")
        if not state:
            raise HTTPException(400, "Missing state parameter")
        return await provider.get_login_page(state)

    async def login_post(request: Request) -> Response:
        return await provider.handle_login_callback(request)

    routes.append(Route("/login", endpoint=login_get, methods=["GET"]))
    routes.append(Route("/login", endpoint=login_post, methods=["POST"]))
    log.info(
        "MCP OAuth AS mounted (issuer=%s authorize=%s/authorize token=%s/token)",
        auth.issuer_url,
        str(auth.issuer_url).rstrip("/"),
        str(auth.issuer_url).rstrip("/"),
    )
    return routes
