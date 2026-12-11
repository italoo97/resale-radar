"""Mercado Livre pelo catálogo (client_credentials), com a API simulada."""
from __future__ import annotations

import pytest

from app import config
from app.core.matching import same_product
from app.marketplaces import mercadolivre as ml


class Resp:
    def __init__(self, status: int, data: dict | None = None):
        self.status_code, self._data = status, data or {}

    def json(self):
        return self._data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


@pytest.fixture(autouse=True)
def creds(monkeypatch):
    monkeypatch.setattr(config, "ML_CLIENT_ID", "id")
    monkeypatch.setattr(config, "ML_CLIENT_SECRET", "secret")
    ml._token.update(value=None, expires_at=0.0)


def fake_api(monkeypatch, routes: dict, calls: list):
    def post(url, data=None, timeout=None):
        calls.append(("POST", url, data.get("grant_type")))
        return Resp(200, {"access_token": "tok", "expires_in": 21600})

    def get(url, params=None, headers=None, timeout=None):
        calls.append(("GET", url.removeprefix(ml.API), params))
        assert headers["Authorization"] == "Bearer tok"
        status, data = routes[url.removeprefix(ml.API)]
        return Resp(status, data)

    monkeypatch.setattr(ml.httpx, "post", post)
    monkeypatch.setattr(ml.httpx, "get", get)


PRODUCT = {"id": "MLB123", "name": "Air Fryer Mondial 4L Preta",
           "attributes": [{"id": "GTIN", "value_name": "7891000100103"}]}


def test_gtin_search_uses_catalog_and_returns_new_items_only(monkeypatch):
    calls: list = []
    fake_api(monkeypatch, {
        "/products/search": (200, {"results": [PRODUCT]}),
        "/products/MLB123/items": (200, {"results": [
            {"item_id": "MLB1", "price": 399.9, "condition": "new"},
            {"item_id": "MLB2", "price": 389.0, "condition": "new"},
            {"item_id": "MLB3", "price": 150.0, "condition": "used"},
        ]}),
    }, calls)
    out = ml.MercadoLivre().search("7891000100103")
    assert [l.price for l in out] == [399.9, 389.0]
    assert out[0].url == "https://www.mercadolivre.com.br/p/MLB123" and out[0].gtin == "7891000100103"
    assert calls[0] == ("POST", f"{ml.API}/oauth/token", "client_credentials")
    assert calls[1][2] == {"site_id": "MLB", "status": "active", "product_identifier": "7891000100103"}
    # o Motor 2 casa por GTIN exato
    assert same_product("Fritadeira qualquer", "7891000100103", out[0].title, out[0].gtin, 80)


def test_text_search_and_token_is_reused(monkeypatch):
    calls: list = []
    fake_api(monkeypatch, {
        "/products/search": (200, {"results": [PRODUCT]}),
        "/products/MLB123/items": (200, {"results": [{"price": 400}]}),
    }, calls)
    m = ml.MercadoLivre()
    m.search("air fryer 4l")
    m.search("air fryer 4l")
    assert sum(1 for c in calls if c[0] == "POST") == 1  # token em memória
    assert calls[1][2]["q"] == "air fryer 4l"


def test_blocked_endpoint_returns_empty_not_crash(monkeypatch, caplog):
    calls: list = []
    fake_api(monkeypatch, {"/products/search": (403, {})}, calls)
    assert ml.MercadoLivre().search("air fryer") == []
    assert "recusou" in caplog.text


def test_disabled_without_credentials(monkeypatch):
    monkeypatch.setattr(config, "ML_CLIENT_SECRET", "")
    assert not ml.MercadoLivre().enabled()
