"""TokenVerifier: OAuth access tokens, or static MCP_CLIENT_SECRET / PORTAL_TOKEN Bearer."""
from __future__ import annotations

import secrets
import time

from mcp.server.auth.provider import AccessToken, TokenVerifier

from app.mcp.oauth_provider import MCP_SCOPE, OfertasOAuthProvider, mcp_client_secret


class CombinedTokenVerifier(TokenVerifier):
    """Accept OAuth-issued tokens; fall back to a static client secret for CLI / xAI API."""

    def __init__(self, provider: OfertasOAuthProvider, *, resource: str | None = None) -> None:
        self.provider = provider
        self.resource = resource

    async def verify_token(self, token: str) -> AccessToken | None:
        oauth = await self.provider.load_access_token(token)
        if oauth is not None:
            return oauth

        expected = mcp_client_secret()
        if not expected or not token:
            return None
        if len(token) != len(expected) or not secrets.compare_digest(
            token.encode(), expected.encode()
        ):
            return None
        return AccessToken(
            token=token,
            client_id="static-bearer",
            scopes=[MCP_SCOPE],
            expires_at=int(time.time()) + 86400,
            resource=self.resource,
            subject="owner",
        )
