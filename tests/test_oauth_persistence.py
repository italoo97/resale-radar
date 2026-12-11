"""Fase 3: OAuth do MCP persistido (só hash) e audit_log."""
from __future__ import annotations

import asyncio
import json
import os
import time

import pytest
from mcp.server.auth.provider import AuthorizationCode
from mcp.shared.auth import OAuthClientInformationFull
from pydantic import AnyHttpUrl, AnyUrl
from sqlalchemy import select

from app import config, database as db
from app.database.models import AuditLog, McpOAuthClient, McpOAuthToken
from app.mcp import oauth_provider as op_mod
from app.mcp.oauth_provider import OfertasOAuthProvider

GROK = "https://grok.com/connectors-oauth-exchange-code/"


@pytest.fixture(autouse=True)
def _db(tmp_path):
    path = str(tmp_path / "oauth.db")
    old = config.DB_PATH, config.DATABASE_URL
    config.DB_PATH, config.DATABASE_URL = path, ""
    os.environ["DB_PATH"] = path
    db.get_engine(reset=True)
    yield path
    config.DB_PATH, config.DATABASE_URL = old
    db.get_engine(reset=True)


def _client(cid: str = "dcr-1") -> OAuthClientInformationFull:
    return OAuthClientInformationFull(
        client_id=cid, redirect_uris=[AnyUrl(GROK)], token_endpoint_auth_method="none",
        grant_types=["authorization_code", "refresh_token"], response_types=["code"],
        scope="mcp", client_name="Grok",
    )


def _code(p: OfertasOAuthProvider, client_id: str) -> AuthorizationCode:
    code = AuthorizationCode(
        code="mcp_c1", client_id=client_id, redirect_uri=AnyHttpUrl(GROK),
        redirect_uri_provided_explicitly=True, expires_at=time.time() + 300, scopes=["mcp"],
        code_challenge="x", resource=None, subject="owner",
    )
    p.auth_codes[code.code] = code
    return code


def _run(coro):
    return asyncio.run(coro)


def test_tokens_survive_restart_and_only_hashes_are_stored(_db):
    p = OfertasOAuthProvider(server_url="https://x.fly.dev")
    client = _client()
    _run(p.register_client(client))
    tok = _run(p.exchange_authorization_code(client, _code(p, client.client_id)))

    restarted = OfertasOAuthProvider(server_url="https://x.fly.dev")  # novo processo, memória vazia
    assert _run(restarted.get_client("dcr-1")).client_name == "Grok"
    access = _run(restarted.load_access_token(tok.access_token))
    assert access is not None and access.client_id == "dcr-1" and access.scopes == ["mcp"]

    raw = open(_db, "rb").read()
    assert tok.access_token.encode() not in raw and tok.refresh_token.encode() not in raw
    with db.connect() as s:
        hashes = {t.token_hash for t in s.scalars(select(McpOAuthToken))}
    assert op_mod._hash(tok.access_token) in hashes


def test_refresh_rotates_and_old_refresh_dies():
    p = OfertasOAuthProvider(server_url="https://x.fly.dev")
    client = _client()
    _run(p.register_client(client))
    first = _run(p.exchange_authorization_code(client, _code(p, client.client_id)))
    rt = _run(p.load_refresh_token(client, first.refresh_token))
    second = _run(p.exchange_refresh_token(client, rt, []))
    assert second.refresh_token != first.refresh_token
    assert _run(p.load_refresh_token(client, first.refresh_token)) is None
    assert _run(p.load_access_token(second.access_token)) is not None
    # refresh de outro cliente não serve
    assert _run(p.load_refresh_token(_client("other"), second.refresh_token)) is None


def test_revoke_kills_the_whole_grant():
    p = OfertasOAuthProvider(server_url="https://x.fly.dev")
    client = _client()
    _run(p.register_client(client))
    tok = _run(p.exchange_authorization_code(client, _code(p, client.client_id)))
    _run(p.revoke_token(_run(p.load_refresh_token(client, tok.refresh_token))))
    assert _run(p.load_access_token(tok.access_token)) is None
    assert _run(p.load_refresh_token(client, tok.refresh_token)) is None


def test_expired_access_token_is_rejected():
    p = OfertasOAuthProvider(server_url="https://x.fly.dev")
    client = _client()
    _run(p.register_client(client))
    tok = _run(p.exchange_authorization_code(client, _code(p, client.client_id)))
    with db.connect() as s:
        row = s.get(McpOAuthToken, op_mod._hash(tok.access_token))
        row.expires_at = int(time.time()) - 1
    assert _run(p.load_access_token(tok.access_token)) is None


def test_client_registration_cap_and_idle_cleanup(monkeypatch):
    monkeypatch.setattr(op_mod, "MAX_CLIENTS", 2)
    p = OfertasOAuthProvider(server_url="https://x.fly.dev")
    _run(p.register_client(_client("a")))
    _run(p.register_client(_client("b")))
    with pytest.raises(ValueError, match="limit"):
        _run(p.register_client(_client("c")))
    with db.connect() as s:  # "a" ficou sem uso por 31 dias
        s.get(McpOAuthClient, "a").created_at = db.ago(days=31)
    _run(p.register_client(_client("c")))
    assert _run(p.get_client("a")) is None and _run(p.get_client("c")) is not None


def test_audit_log_records_oauth_and_catalog_writes(monkeypatch):
    monkeypatch.setattr("app.mcp.service._sync_in_background", lambda: None)
    monkeypatch.setattr(
        "app.security.urls.socket.getaddrinfo",
        lambda host, port, *a, **k: [(None, None, None, None, ("93.184.216.34", port))],
    )
    from app.mcp.service import register_product, register_variation, update_variation

    p = OfertasOAuthProvider(server_url="https://x.fly.dev")
    client = _client()
    _run(p.register_client(client))
    _run(p.exchange_authorization_code(client, _code(p, client.client_id)))

    prod = register_product("Drone")
    register_product("Drone")  # repetido: não gera linha nova
    v = register_variation(prod["id"], "Mini", "https://loja.com/drone", target_price=900)
    update_variation(v["id"], target_price=850)
    update_variation(v["id"], target_price=850)  # sem mudança: não audita

    with db.connect() as s:
        rows = [(a.actor, a.action, a.entity, a.changes) for a in s.scalars(select(AuditLog).order_by(AuditLog.id))]
    actions = [(r[1], r[2]) for r in rows]
    assert actions == [
        ("register", "oauth_client"), ("token_issued", "oauth_client"),
        ("create", "product"), ("create", "variation"), ("update", "variation"),
    ]
    assert rows[2][0] == "mcp:stdio"
    assert json.loads(rows[4][3]) == {"target_price_cents": [90000, 85000]}
    assert all("mcp_" not in (r[3] or "") for r in rows)  # nenhum token no log
