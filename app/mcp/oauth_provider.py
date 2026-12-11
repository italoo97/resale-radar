"""In-process MCP OAuth 2.1 AS (authorization code + PKCE) for Grok connectors.

Login proves possession of MCP_OAUTH_PASSWORD in the browser during the Grok
redirect — never paste secrets into chat. Each secret is dedicated: no fallback
to PORTAL_TOKEN (an XSS or leak of one must not unlock the others).
"""
from __future__ import annotations

import html
import logging
import os
import secrets
import time
from collections import deque
from urllib.parse import urlparse
from typing import Any

from pydantic import AnyHttpUrl, AnyUrl
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse, Response

from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    OAuthAuthorizationServerProvider,
    RefreshToken,
    construct_redirect_uri,
)
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken

log = logging.getLogger(__name__)

MCP_SCOPE = "mcp"
GROK_REDIRECT_URI = "https://grok.com/connectors-oauth-exchange-code/"
DEFAULT_GROK_CLIENT_ID = "ofertas-grok"

STATE_TTL_S = 600          # state/login pendente expira em 10 min
MAX_PENDING_STATES = 1000  # teto anti-DoS do /authorize anônimo
MAX_CLIENTS = int(os.getenv("MCP_MAX_CLIENTS", "20"))  # teto do DCR aberto
LOGIN_MAX_ATTEMPTS = 5     # por IP
LOGIN_WINDOW_S = 900       # 15 min

def login_headers(redirect_uri: str) -> dict[str, str]:
    """Página de login sem script nenhum: CSP fecha qualquer XSS residual.

    `form-action` também vale para o redirect que vem depois do POST (Chrome), então
    precisa liberar a origem do `redirect_uri` do cliente (ex.: https://grok.com).
    Esse redirect_uri já foi validado pelo /authorize contra o cadastro do cliente.
    """
    parsed = urlparse(redirect_uri)
    target = f" {parsed.scheme}://{parsed.netloc}" if parsed.scheme in ("http", "https") and parsed.netloc else ""
    return {
        "Content-Security-Policy": (
            "default-src 'none'; style-src 'unsafe-inline'; "
            f"form-action 'self'{target}; frame-ancestors 'none'"
        ),
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer",
        "Cache-Control": "no-store",
    }


def public_base_url() -> str:
    explicit = (os.getenv("MCP_PUBLIC_BASE_URL") or "").strip().rstrip("/")
    if explicit:
        return explicit
    fly_app = (os.getenv("FLY_APP_NAME") or "").strip()
    if fly_app:
        return f"https://{fly_app}.fly.dev"
    return "http://127.0.0.1:8000"


def oauth_client_id() -> str:
    return (os.getenv("MCP_OAUTH_CLIENT_ID") or DEFAULT_GROK_CLIENT_ID).strip() or DEFAULT_GROK_CLIENT_ID


def oauth_login_secret() -> str:
    """Senha do formulário /login (MCP_OAUTH_PASSWORD). Vazio = login desativado (503)."""
    return (os.getenv("MCP_OAUTH_PASSWORD") or "").strip()


def mcp_client_secret() -> str:
    """Bearer estático para CLI / xAI API (MCP_CLIENT_SECRET). Vazio = desativado."""
    return (os.getenv("MCP_CLIENT_SECRET") or "").strip()


class OfertasOAuthProvider(OAuthAuthorizationServerProvider[AuthorizationCode, RefreshToken, AccessToken]):
    """Authorization-code + PKCE provider with in-memory codes/tokens (single Fly machine)."""

    def __init__(self, *, server_url: str, login_path: str = "/login") -> None:
        self.server_url = server_url.rstrip("/")
        self.auth_callback_url = f"{self.server_url}{login_path}"
        self.clients: dict[str, OAuthClientInformationFull] = {}
        self.auth_codes: dict[str, AuthorizationCode] = {}
        self.tokens: dict[str, AccessToken] = {}
        self.refresh_tokens: dict[str, RefreshToken] = {}
        self.state_mapping: dict[str, dict[str, str | None]] = {}
        self._state_created: dict[str, float] = {}
        # ponytail: estado e rate limit em memória — vale para uma máquina Fly só.
        self._login_failures: dict[str, deque[float]] = {}
        self._register_grok_client()

    def _prune_states(self) -> None:
        cutoff = time.time() - STATE_TTL_S
        for st in [k for k, t in self._state_created.items() if t < cutoff]:
            self._state_created.pop(st, None)
            self.state_mapping.pop(st, None)

    def _check_rate_limit(self, ip: str) -> None:
        now = time.time()
        q = self._login_failures.setdefault(ip, deque())
        while q and q[0] < now - LOGIN_WINDOW_S:
            q.popleft()
        if len(q) >= LOGIN_MAX_ATTEMPTS:
            raise HTTPException(429, "Muitas tentativas. Tente de novo em 15 minutos.")

    def _record_failure(self, ip: str) -> None:
        self._login_failures.setdefault(ip, deque()).append(time.time())

    def _register_grok_client(self) -> None:
        client_id = oauth_client_id()
        self.clients[client_id] = OAuthClientInformationFull(
            client_id=client_id,
            client_secret=None,
            redirect_uris=[AnyUrl(GROK_REDIRECT_URI)],
            token_endpoint_auth_method="none",
            grant_types=["authorization_code", "refresh_token"],
            response_types=["code"],
            scope=MCP_SCOPE,
            client_name="Grok",
            application_type="web",
        )
        log.info("MCP OAuth pre-registered public client_id=%s (PKCE, Grok redirect)", client_id)

    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        return self.clients.get(client_id)

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        if not client_info.client_id:
            raise ValueError("No client_id provided")
        if client_info.client_id not in self.clients and len(self.clients) >= MAX_CLIENTS:
            raise ValueError("client registration limit reached")
        self.clients[client_info.client_id] = client_info

    async def authorize(self, client: OAuthClientInformationFull, params: AuthorizationParams) -> str:
        self._prune_states()
        if len(self.state_mapping) >= MAX_PENDING_STATES:
            raise ValueError("too many pending authorizations")
        state = params.state or secrets.token_hex(16)
        self._state_created[state] = time.time()
        self.state_mapping[state] = {
            "redirect_uri": str(params.redirect_uri),
            "code_challenge": params.code_challenge,
            "redirect_uri_provided_explicitly": str(params.redirect_uri_provided_explicitly),
            "client_id": client.client_id,
            "resource": params.resource,
        }
        return f"{self.auth_callback_url}?state={state}"

    async def get_login_page(self, state: str) -> HTMLResponse:
        self._prune_states()
        if not state or state not in self.state_mapping:
            raise HTTPException(400, "Invalid or expired state")
        safe_state = html.escape(state, quote=True)
        page = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>Autorizar MCP — Ofertas</title>
  <style>
    body {{ font-family: system-ui, sans-serif; max-width: 28rem; margin: 3rem auto; padding: 0 1rem;
           background: #0f1419; color: #e7ecf3; }}
    label {{ display: block; margin-bottom: 0.35rem; font-size: 0.9rem; }}
    input {{ width: 100%; padding: 0.65rem 0.75rem; border-radius: 6px; border: 1px solid #334; background: #1a222d; color: inherit; box-sizing: border-box; }}
    button {{ margin-top: 1rem; width: 100%; padding: 0.75rem; border: 0; border-radius: 6px;
              background: #3d8bfd; color: #fff; font-weight: 600; cursor: pointer; }}
    p {{ color: #9aa7b8; font-size: 0.9rem; line-height: 1.45; }}
  </style>
</head>
<body>
  <h1>Autorizar Grok → Ofertas MCP</h1>
  <p>Digite a senha do runner (<code>MCP_OAUTH_PASSWORD</code>).
     Não cole tokens no chat do Cursor/Grok — só neste formulário do browser.</p>
  <form method="post" action="/login">
    <input type="hidden" name="state" value="{safe_state}"/>
    <label for="password">Senha do runner</label>
    <input id="password" name="password" type="password" autocomplete="current-password" required autofocus/>
    <button type="submit">Autorizar</button>
  </form>
</body>
</html>"""
        redirect_uri = self.state_mapping[state].get("redirect_uri") or ""
        return HTMLResponse(content=page, headers=login_headers(redirect_uri))

    async def handle_login_callback(self, request: Request) -> Response:
        form = await request.form()
        password = form.get("password")
        state = form.get("state")
        if not password or not state:
            raise HTTPException(400, "Missing password or state")
        if not isinstance(password, str) or not isinstance(state, str):
            raise HTTPException(400, "Invalid parameter types")
        ip = request.client.host if request.client else "unknown"
        redirect_uri = await self._complete_login(password, state, ip=ip)
        return RedirectResponse(url=redirect_uri, status_code=302)

    async def _complete_login(self, password: str, state: str, *, ip: str = "unknown") -> str:
        self._check_rate_limit(ip)
        self._prune_states()
        state_data = self.state_mapping.get(state)
        if not state_data:
            raise HTTPException(400, "Invalid or expired state")

        expected = oauth_login_secret()
        if not expected:
            raise HTTPException(503, "MCP_OAUTH_PASSWORD não configurado")
        if not secrets.compare_digest(password.encode(), expected.encode()):
            self._record_failure(ip)
            raise HTTPException(401, "Invalid credentials")

        redirect_uri = state_data["redirect_uri"]
        code_challenge = state_data["code_challenge"]
        redirect_uri_provided_explicitly = state_data["redirect_uri_provided_explicitly"] == "True"
        client_id = state_data["client_id"]
        resource = state_data.get("resource")
        assert redirect_uri is not None
        assert code_challenge is not None
        assert client_id is not None

        new_code = f"mcp_{secrets.token_hex(16)}"
        self.auth_codes[new_code] = AuthorizationCode(
            code=new_code,
            client_id=client_id,
            redirect_uri=AnyHttpUrl(redirect_uri),
            redirect_uri_provided_explicitly=redirect_uri_provided_explicitly,
            expires_at=time.time() + 300,
            scopes=[MCP_SCOPE],
            code_challenge=code_challenge,
            resource=resource,
            subject="owner",
        )
        del self.state_mapping[state]
        self._state_created.pop(state, None)
        self._login_failures.pop(ip, None)
        return construct_redirect_uri(redirect_uri, code=new_code, state=state)

    async def load_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: str
    ) -> AuthorizationCode | None:
        return self.auth_codes.get(authorization_code)

    async def exchange_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: AuthorizationCode
    ) -> OAuthToken:
        if authorization_code.code not in self.auth_codes:
            raise ValueError("Invalid authorization code")
        if not client.client_id:
            raise ValueError("No client_id provided")

        access = f"mcp_{secrets.token_hex(32)}"
        refresh = f"mcp_r_{secrets.token_hex(32)}"
        expires_in = 3600
        self.tokens[access] = AccessToken(
            token=access,
            client_id=client.client_id,
            scopes=authorization_code.scopes,
            expires_at=int(time.time()) + expires_in,
            resource=authorization_code.resource,
            subject=authorization_code.subject,
        )
        self.refresh_tokens[refresh] = RefreshToken(
            token=refresh,
            client_id=client.client_id,
            scopes=authorization_code.scopes,
            expires_at=int(time.time()) + 86400 * 30,
            resource=authorization_code.resource,
            subject=authorization_code.subject,
        )
        del self.auth_codes[authorization_code.code]
        return OAuthToken(
            access_token=access,
            token_type="Bearer",
            expires_in=expires_in,
            scope=" ".join(authorization_code.scopes),
            refresh_token=refresh,
        )

    async def load_access_token(self, token: str) -> AccessToken | None:
        access_token = self.tokens.get(token)
        if not access_token:
            return None
        if access_token.expires_at and access_token.expires_at < time.time():
            del self.tokens[token]
            return None
        return access_token

    async def load_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: str
    ) -> RefreshToken | None:
        stored = self.refresh_tokens.get(refresh_token)
        if not stored or stored.client_id != client.client_id:
            return None
        if stored.expires_at and stored.expires_at < time.time():
            del self.refresh_tokens[refresh_token]
            return None
        return stored

    async def exchange_refresh_token(
        self,
        client: OAuthClientInformationFull,
        refresh_token: RefreshToken,
        scopes: list[str],
    ) -> OAuthToken:
        if refresh_token.token not in self.refresh_tokens:
            raise ValueError("Invalid refresh token")
        if not client.client_id:
            raise ValueError("No client_id provided")
        use_scopes = scopes or refresh_token.scopes
        access = f"mcp_{secrets.token_hex(32)}"
        new_refresh = f"mcp_r_{secrets.token_hex(32)}"
        expires_in = 3600
        self.tokens[access] = AccessToken(
            token=access,
            client_id=client.client_id,
            scopes=use_scopes,
            expires_at=int(time.time()) + expires_in,
            resource=refresh_token.resource,
            subject=refresh_token.subject,
        )
        self.refresh_tokens[new_refresh] = RefreshToken(
            token=new_refresh,
            client_id=client.client_id,
            scopes=use_scopes,
            expires_at=refresh_token.expires_at,
            resource=refresh_token.resource,
            subject=refresh_token.subject,
        )
        del self.refresh_tokens[refresh_token.token]
        return OAuthToken(
            access_token=access,
            token_type="Bearer",
            expires_in=expires_in,
            scope=" ".join(use_scopes),
            refresh_token=new_refresh,
        )

    async def revoke_token(self, token: str, token_type_hint: str | None = None) -> None:  # type: ignore[override]
        self.tokens.pop(token, None)
        self.refresh_tokens.pop(token, None)
