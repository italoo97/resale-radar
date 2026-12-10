"""Auth da API: 503 sem PORTAL_TOKEN; 401 com token errado."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.api.app import app


def test_api_503_without_portal_token(monkeypatch):
    monkeypatch.setattr("app.api.deps.config.PORTAL_TOKEN", "")
    client = TestClient(app)
    r = client.get("/api/deals")
    assert r.status_code == 503
    assert "PORTAL_TOKEN" in r.text


def test_api_401_wrong_token(monkeypatch):
    monkeypatch.setattr("app.api.deps.config.PORTAL_TOKEN", "expected-secret")
    client = TestClient(app)
    r = client.get("/api/deals", headers={"X-Token": "wrong"})
    assert r.status_code == 401


def test_api_401_missing_xtoken_header(monkeypatch):
    monkeypatch.setattr("app.api.deps.config.PORTAL_TOKEN", "expected-secret")
    client = TestClient(app)
    r = client.get("/api/deals")
    assert r.status_code == 401


def test_api_ok_with_xtoken_header(monkeypatch):
    monkeypatch.setattr("app.api.deps.config.PORTAL_TOKEN", "expected-secret")
    client = TestClient(app)
    r = client.get("/api/deals", headers={"X-Token": "expected-secret"})
    assert r.status_code == 200


def test_api_ignores_query_token(monkeypatch):
    monkeypatch.setattr("app.api.deps.config.PORTAL_TOKEN", "expected-secret")
    client = TestClient(app)
    r = client.get("/api/deals?token=expected-secret")
    assert r.status_code == 401
