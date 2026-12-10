"""ASGI gate for public MCP HTTP — Bearer or X-Token vs PORTAL_TOKEN."""
from __future__ import annotations

import secrets
from typing import Any

from app import config


def _extract_token(headers: list[tuple[bytes, bytes]]) -> str:
    x_token = ""
    authorization = ""
    for key, value in headers:
        lk = key.decode("latin-1").lower()
        if lk == "x-token":
            x_token = value.decode("latin-1").strip()
        elif lk == "authorization":
            authorization = value.decode("latin-1").strip()
    if authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return x_token


async def _json_response(send: Any, status: int, body: bytes) -> None:
    headers = [(b"content-type", b"application/json")]
    if status == 401:
        headers.append((b"www-authenticate", b"Bearer"))
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": body})


class PortalTokenASGIMiddleware:
    """Reject unauthenticated MCP traffic before it hits streamable-http."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        expected = (config.PORTAL_TOKEN or "").strip()
        if not expected:
            await _json_response(
                send, 503, b'{"ok":false,"error":"PORTAL_TOKEN nao configurado"}'
            )
            return

        given = _extract_token(list(scope.get("headers") or []))
        if len(given) != len(expected) or not secrets.compare_digest(
            given.encode(), expected.encode()
        ):
            await _json_response(send, 401, b'{"ok":false,"error":"token invalido"}')
            return

        await self.app(scope, receive, send)
