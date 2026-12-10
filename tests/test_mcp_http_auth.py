"""Public MCP /mcp requires Bearer or X-Token (PORTAL_TOKEN)."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.api.app import app


@pytest.fixture(scope="module")
def client():
    # session_manager.run() só pode subir uma vez por instância
    with TestClient(app) as c:
        yield c


def test_mcp_http_401_without_token(client, monkeypatch):
    monkeypatch.setattr("app.mcp.http_auth.config.PORTAL_TOKEN", "expected-secret")
    r = client.post("/mcp", json={})
    assert r.status_code == 401


def test_mcp_http_401_wrong_bearer(client, monkeypatch):
    monkeypatch.setattr("app.mcp.http_auth.config.PORTAL_TOKEN", "expected-secret")
    r = client.post("/mcp", headers={"Authorization": "Bearer wrong"}, json={})
    assert r.status_code == 401


def test_mcp_http_accepts_xtoken_past_auth_gate(client, monkeypatch):
    monkeypatch.setattr("app.mcp.http_auth.config.PORTAL_TOKEN", "expected-secret")
    r = client.post("/mcp", headers={"X-Token": "expected-secret"}, json={})
    assert r.status_code not in (401, 503)


def test_mcp_http_accepts_bearer_past_auth_gate(client, monkeypatch):
    monkeypatch.setattr("app.mcp.http_auth.config.PORTAL_TOKEN", "expected-secret")
    r = client.post(
        "/mcp", headers={"Authorization": "Bearer expected-secret"}, json={}
    )
    assert r.status_code not in (401, 503)
