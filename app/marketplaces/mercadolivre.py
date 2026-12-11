"""Mercado Livre — preço de revenda pelo **catálogo** da API oficial.

A busca pública `/sites/MLB/search` (e `/items/*` de outros vendedores) responde 403 para
apps de terceiros desde 2025. O catálogo continua aberto:

    /products/search?site_id=MLB&status=active&(product_identifier=<GTIN> | q=<texto>)
        → produtos do catálogo (cada um = um produto exato, ex.: "iPhone 15 128GB Preto")
    /products/{id}/items
        → anúncios de vários vendedores **daquele mesmo produto**, com preço

Vantagem: os anúncios de um produto de catálogo são o mesmo produto por definição, então o
casamento por título vira só um filtro de segurança.

Auth: `client_credentials` (só ML_CLIENT_ID + ML_CLIENT_SECRET). Sem login de usuário e
sem refresh token: nada de segredo guardado no banco; o token fica em memória até expirar.
"""
from __future__ import annotations

import logging
import re
import threading
import time

import httpx

from app import config
from .base import Listing, Marketplace

log = logging.getLogger(__name__)
API = "https://api.mercadolibre.com"
CATALOG_URL = "https://www.mercadolivre.com.br/p/{id}"
MAX_PRODUCTS = 3   # produtos de catálogo consultados por busca
TIMEOUT = 20

_token: dict = {"value": None, "expires_at": 0.0}
_token_lock = threading.Lock()


class MLBlocked(RuntimeError):
    """A API recusou (401/403): credencial errada ou endpoint fechado para o app."""


def _access_token() -> str:
    with _token_lock:
        if _token["value"] and time.time() < _token["expires_at"]:
            return _token["value"]
        r = httpx.post(f"{API}/oauth/token", data={
            "grant_type": "client_credentials",
            "client_id": config.ML_CLIENT_ID,
            "client_secret": config.ML_CLIENT_SECRET,
        }, timeout=TIMEOUT)
        if r.status_code in (400, 401, 403):
            raise MLBlocked(f"oauth {r.status_code}: confira ML_CLIENT_ID/ML_CLIENT_SECRET")
        r.raise_for_status()
        data = r.json()
        _token["value"] = data["access_token"]
        _token["expires_at"] = time.time() + int(data.get("expires_in", 21600)) - 300
        return _token["value"]


def _get(path: str, params: dict | None = None) -> dict:
    r = httpx.get(f"{API}{path}", params=params,
                  headers={"Authorization": f"Bearer {_access_token()}"}, timeout=TIMEOUT)
    if r.status_code in (401, 403):
        if r.status_code == 401:
            _token["value"] = None  # token vencido antes da hora: pega outro no próximo uso
        raise MLBlocked(f"{path.split('?')[0]} {r.status_code}")
    r.raise_for_status()
    return r.json()


def _gtin_of(product: dict) -> str | None:
    for a in product.get("attributes") or []:
        if a.get("id") == "GTIN" and a.get("value_name"):
            return str(a["value_name"]).split(",")[0].strip()
    return None


def search_catalog(query: str) -> list[dict]:
    """Produtos do catálogo para um GTIN (busca exata) ou texto."""
    params = {"site_id": "MLB", "status": "active"}
    if re.fullmatch(r"\d{8,14}", query):
        params["product_identifier"] = query
    else:
        params["q"] = query
    return (_get("/products/search", params).get("results") or [])[:MAX_PRODUCTS]


def catalog_prices(product_id: str) -> list[float]:
    """Preços dos anúncios novos de um produto de catálogo."""
    out = []
    for it in _get(f"/products/{product_id}/items").get("results") or []:
        if it.get("condition") not in (None, "new"):
            continue
        price = it.get("price")
        if isinstance(price, (int, float)) and price > 0:
            out.append(float(price))
    return out


class MercadoLivre(Marketplace):
    name = "Mercado Livre"

    def __init__(self):
        self.fee_pct = config.ML_FEE_PCT
        self.fixed_fee = config.ML_FIXED_FEE

    def enabled(self) -> bool:
        return bool(config.ML_CLIENT_ID and config.ML_CLIENT_SECRET)

    def search(self, query: str, limit: int = 30) -> list[Listing]:
        """Um `Listing` por anúncio, já agrupado no produto de catálogo certo.

        Com GTIN, o `gtin` do Listing é o do produto: `same_product` casa por GTIN exato.
        """
        try:
            products = search_catalog(query)
            out: list[Listing] = []
            for p in products:
                gtin = _gtin_of(p) or (query if query.isdigit() else None)
                url = CATALOG_URL.format(id=p["id"])
                for price in catalog_prices(p["id"]):
                    out.append(Listing(self.name, p.get("name") or "", price, url, gtin=gtin,
                                       condition="new"))
                    if len(out) >= limit:
                        return out
            return out
        except MLBlocked as e:
            log.warning("Mercado Livre recusou a consulta (%s); canal sem dados neste ciclo", e)
            return []
