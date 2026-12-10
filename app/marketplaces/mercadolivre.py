"""Mercado Livre — API oficial. Toda chamada exige access token.

Primeira vez: rode `python -m app.cli ml-auth` para trocar o code por tokens.
Depois o refresh é automático (tokens ficam na tabela kv).
"""
import json
import logging
import time

import httpx

from app import config, database as db
from .base import Listing, Marketplace

log = logging.getLogger(__name__)
API = "https://api.mercadolibre.com"
AUTH_URL = "https://auth.mercadolivre.com.br/authorization"


def auth_url() -> str:
    return (f"{AUTH_URL}?response_type=code&client_id={config.ML_CLIENT_ID}"
            f"&redirect_uri={config.ML_REDIRECT_URI}")


def _save(conn, data: dict) -> None:
    data["expires_at"] = time.time() + int(data.get("expires_in", 21600)) - 300
    db.kv_set(conn, "ml_token", json.dumps(data))


def exchange_code(conn, code: str) -> None:
    r = httpx.post(f"{API}/oauth/token", data={
        "grant_type": "authorization_code", "client_id": config.ML_CLIENT_ID,
        "client_secret": config.ML_CLIENT_SECRET, "code": code,
        "redirect_uri": config.ML_REDIRECT_URI}, timeout=20)
    r.raise_for_status()
    _save(conn, r.json())


def get_token(conn) -> str | None:
    raw = db.kv_get(conn, "ml_token")
    if not raw:
        return None
    tok = json.loads(raw)
    if time.time() < tok.get("expires_at", 0):
        return tok["access_token"]
    r = httpx.post(f"{API}/oauth/token", data={
        "grant_type": "refresh_token", "client_id": config.ML_CLIENT_ID,
        "client_secret": config.ML_CLIENT_SECRET, "refresh_token": tok["refresh_token"]}, timeout=20)
    r.raise_for_status()
    data = r.json()
    # O refresh token do ML é de uso único: persiste já, numa sessão própria,
    # para não perder o token novo se o ciclo der rollback depois.
    with db.connect() as own:
        _save(own, data)
    return data["access_token"]


class MercadoLivre(Marketplace):
    name = "Mercado Livre"

    def __init__(self, conn):
        self.conn = conn
        self.fee_pct = config.ML_FEE_PCT
        self.fixed_fee = config.ML_FIXED_FEE

    def enabled(self) -> bool:
        return bool(config.ML_CLIENT_ID and db.kv_get(self.conn, "ml_token"))

    def search(self, query: str, limit: int = 30) -> list[Listing]:
        token = get_token(self.conn)
        r = httpx.get(f"{API}/sites/MLB/search",
                      params={"q": query, "limit": min(limit, 50), "condition": "new"},
                      headers={"Authorization": f"Bearer {token}"}, timeout=20)
        if r.status_code in (401, 403):
            log.warning("ML recusou a busca (%s): %s", r.status_code, r.text[:200])
            return []
        r.raise_for_status()
        out = []
        for it in r.json().get("results", []):
            gtin = None
            for a in it.get("attributes", []) or []:
                if a.get("id") == "GTIN":
                    gtin = a.get("value_name")
            out.append(Listing(self.name, it["title"], float(it["price"]), it.get("permalink", ""),
                               gtin=gtin, sold=it.get("sold_quantity"), condition=it.get("condition")))
        return out
