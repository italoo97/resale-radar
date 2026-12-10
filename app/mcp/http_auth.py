"""Legacy X-Token → Authorization: Bearer rewrite for MCP HTTP clients."""
from __future__ import annotations

from typing import Any


class XTokenToBearerASGIMiddleware:
    """If Authorization is missing, promote X-Token to Bearer (no query-string auth)."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = list(scope.get("headers") or [])
        has_auth = any(k.lower() == b"authorization" for k, _ in headers)
        x_token = next((v for k, v in headers if k.lower() == b"x-token"), None)
        if not has_auth and x_token:
            headers.append((b"authorization", b"Bearer " + x_token))
            scope = {**scope, "headers": headers}

        await self.app(scope, receive, send)
