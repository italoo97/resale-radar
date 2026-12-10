"""Shopee — Affiliate Open API (GraphQL). Precisa de conta aprovada em affiliate.shopee.com.br.

Assinatura: SHA256(appId + timestamp + payload + secret).
Confira os nomes dos campos na doc do seu painel de afiliado; se mudarem, ajuste QUERY.
"""
import hashlib
import json
import logging
import time

import httpx

from app import config
from .base import Listing, Marketplace

log = logging.getLogger(__name__)
ENDPOINT = "https://open-api.affiliate.shopee.com.br/graphql"

QUERY = """query($keyword: String, $limit: Int) {
  productOfferV2(keyword: $keyword, limit: $limit, sortType: 2) {
    nodes { itemId productName price priceMin priceMax sales offerLink productLink shopName }
  }
}"""


def sign(app_id: str, secret: str, payload: str, ts: int) -> str:
    return hashlib.sha256(f"{app_id}{ts}{payload}{secret}".encode()).hexdigest()


class Shopee(Marketplace):
    name = "Shopee"

    def __init__(self):
        self.fee_pct = config.SHOPEE_FEE_PCT
        self.fixed_fee = config.SHOPEE_FIXED_FEE

    def enabled(self) -> bool:
        return bool(config.SHOPEE_APP_ID and config.SHOPEE_SECRET)

    def search(self, query: str, limit: int = 30) -> list[Listing]:
        payload = json.dumps({"query": QUERY, "variables": {"keyword": query, "limit": limit}},
                             separators=(",", ":"))
        ts = int(time.time())
        auth = (f"SHA256 Credential={config.SHOPEE_APP_ID}, Timestamp={ts}, "
                f"Signature={sign(config.SHOPEE_APP_ID, config.SHOPEE_SECRET, payload, ts)}")
        r = httpx.post(ENDPOINT, content=payload, timeout=20,
                       headers={"Content-Type": "application/json", "Authorization": auth})
        r.raise_for_status()
        body = r.json()
        if body.get("errors"):
            log.warning("Shopee erro: %s", body["errors"])
            return []
        nodes = (body.get("data") or {}).get("productOfferV2", {}).get("nodes", [])
        out = []
        for n in nodes:
            price = n.get("priceMin") or n.get("price")
            if price is None:
                continue
            out.append(Listing(self.name, n["productName"], float(price),
                               n.get("offerLink") or n.get("productLink", ""), sold=n.get("sales")))
        return out
