"""Public MCP /mcp requires OAuth Bearer or static MCP_CLIENT_SECRET (sem fallback para PORTAL_TOKEN)."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.api.app import app
from app.mcp.oauth_provider import oauth_client_id


@pytest.fixture(scope="module")
def client():
    # session_manager.run() só pode subir uma vez por instância
    with TestClient(app) as c:
        yield c


def test_mcp_http_401_without_token(client, monkeypatch):
    monkeypatch.setenv("MCP_CLIENT_SECRET", "expected-secret")
    r = client.post("/mcp", json={})
    assert r.status_code == 401
    assert "www-authenticate" in {k.lower() for k in r.headers}


def test_mcp_http_401_wrong_bearer(client, monkeypatch):
    monkeypatch.setenv("MCP_CLIENT_SECRET", "expected-secret")
    r = client.post("/mcp", headers={"Authorization": "Bearer wrong"}, json={})
    assert r.status_code == 401


def test_mcp_http_accepts_xtoken_past_auth_gate(client, monkeypatch):
    monkeypatch.setenv("MCP_CLIENT_SECRET", "expected-secret")
    r = client.post("/mcp", headers={"X-Token": "expected-secret"}, json={})
    assert r.status_code not in (401, 503)


def test_mcp_http_accepts_bearer_past_auth_gate(client, monkeypatch):
    monkeypatch.setenv("MCP_CLIENT_SECRET", "expected-secret")
    r = client.post(
        "/mcp", headers={"Authorization": "Bearer expected-secret"}, json={}
    )
    assert r.status_code not in (401, 503)


def test_oauth_as_metadata(client):
    r = client.get("/.well-known/oauth-authorization-server")
    assert r.status_code == 200
    body = r.json()
    assert body["authorization_endpoint"].endswith("/authorize")
    assert body["token_endpoint"].endswith("/token")
    assert "S256" in body.get("code_challenge_methods_supported", [])


def test_oauth_protected_resource_metadata(client):
    r = client.get("/.well-known/oauth-protected-resource/mcp")
    assert r.status_code == 200
    body = r.json()
    assert body["resource"].endswith("/mcp")
    assert body["authorization_servers"]


def test_oauth_authorize_redirects_to_login(client):
    r = client.get(
        "/authorize",
        params={
            "response_type": "code",
            "client_id": oauth_client_id(),
            "redirect_uri": "https://grok.com/connectors-oauth-exchange-code/",
            "code_challenge": "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM",
            "code_challenge_method": "S256",
            "scope": "mcp",
            "state": "test-state",
        },
        follow_redirects=False,
    )
    assert r.status_code in (302, 307)
    loc = r.headers.get("location", "")
    assert "/login" in loc
    assert "state=" in loc


def _authorize(client, state: str) -> None:
    r = client.get(
        "/authorize",
        params={
            "response_type": "code",
            "client_id": oauth_client_id(),
            "redirect_uri": "https://grok.com/connectors-oauth-exchange-code/",
            "code_challenge": "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM",
            "code_challenge_method": "S256",
            "scope": "mcp",
            "state": state,
        },
        follow_redirects=False,
    )
    assert r.status_code in (302, 307)


def test_portal_token_is_not_mcp_bearer(client, monkeypatch):
    monkeypatch.delenv("MCP_CLIENT_SECRET", raising=False)
    monkeypatch.setattr("app.config.PORTAL_TOKEN", "portal-secret")
    r = client.post("/mcp", headers={"Authorization": "Bearer portal-secret"}, json={})
    assert r.status_code == 401


def test_oauth_login_page_rejects_unknown_state(client):
    r = client.get("/login", params={"state": "orphan-state"})
    assert r.status_code == 400


def test_oauth_login_page_escapes_state_and_sets_csp(client):
    evil = '"><script>alert(1)</script>'
    _authorize(client, evil)
    r = client.get("/login", params={"state": evil})
    assert r.status_code == 200
    assert "<script>alert(1)</script>" not in r.text
    assert "&lt;script&gt;" in r.text
    csp = r.headers["content-security-policy"]
    assert "default-src 'none'" in csp
    # sem form-action: Safari/Chrome bloqueariam o redirect pós-login para o Grok
    assert "form-action" not in csp


def test_oauth_login_success_redirects_to_client(client, monkeypatch):
    monkeypatch.setenv("MCP_OAUTH_PASSWORD", "right-password")
    _authorize(client, "st-ok")
    r = client.post("/login", data={"state": "st-ok", "password": "right-password"},
                    follow_redirects=False)
    assert r.status_code == 302
    assert r.headers["location"].startswith("https://grok.com/connectors-oauth-exchange-code/?code=")
    # clique duplo: mensagem clara em vez de "Invalid or expired state"
    again = client.post("/login", data={"state": "st-ok", "password": "right-password"})
    assert again.status_code == 409 and "já foi autorizado" in again.text


def test_oauth_login_503_without_dedicated_password(client, monkeypatch):
    monkeypatch.delenv("MCP_OAUTH_PASSWORD", raising=False)
    monkeypatch.setattr("app.config.PORTAL_TOKEN", "portal-secret")
    _authorize(client, "st-503")
    r = client.post("/login", data={"state": "st-503", "password": "portal-secret"})
    assert r.status_code == 503


def test_oauth_login_rate_limited(client, monkeypatch):
    monkeypatch.setenv("MCP_OAUTH_PASSWORD", "right-password")
    _authorize(client, "st-rl")
    codes = [
        client.post("/login", data={"state": "st-rl", "password": "wrong"}).status_code
        for _ in range(6)
    ]
    assert codes[:5] == [401] * 5
    assert codes[5] == 429
    # mesmo com a senha certa, segue bloqueado na janela
    r = client.post("/login", data={"state": "st-rl", "password": "right-password"})
    assert r.status_code == 429
