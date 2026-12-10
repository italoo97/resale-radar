"""Public MCP /mcp requires OAuth Bearer or static MCP_CLIENT_SECRET / PORTAL_TOKEN."""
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
    monkeypatch.setattr("app.config.PORTAL_TOKEN", "expected-secret")
    monkeypatch.setattr("app.mcp.oauth_provider.config.PORTAL_TOKEN", "expected-secret")
    r = client.post("/mcp", json={})
    assert r.status_code == 401
    assert "www-authenticate" in {k.lower() for k in r.headers}


def test_mcp_http_401_wrong_bearer(client, monkeypatch):
    monkeypatch.setattr("app.config.PORTAL_TOKEN", "expected-secret")
    monkeypatch.setattr("app.mcp.oauth_provider.config.PORTAL_TOKEN", "expected-secret")
    r = client.post("/mcp", headers={"Authorization": "Bearer wrong"}, json={})
    assert r.status_code == 401


def test_mcp_http_accepts_xtoken_past_auth_gate(client, monkeypatch):
    monkeypatch.setattr("app.config.PORTAL_TOKEN", "expected-secret")
    monkeypatch.setattr("app.mcp.oauth_provider.config.PORTAL_TOKEN", "expected-secret")
    r = client.post("/mcp", headers={"X-Token": "expected-secret"}, json={})
    assert r.status_code not in (401, 503)


def test_mcp_http_accepts_bearer_past_auth_gate(client, monkeypatch):
    monkeypatch.setattr("app.config.PORTAL_TOKEN", "expected-secret")
    monkeypatch.setattr("app.mcp.oauth_provider.config.PORTAL_TOKEN", "expected-secret")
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


def test_oauth_login_page(client):
    r = client.get("/login", params={"state": "orphan-state"})
    assert r.status_code == 200
    assert "Autorizar" in r.text
