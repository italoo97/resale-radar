"""Parser schema.org/Product (JSON-LD) — testável sem navegador."""
from __future__ import annotations

from collections.abc import Iterator

import json
import logging

from app.core.pricing import parse_brl
from app.scraping.browser import Browser, pause
from app.scraping.html_extract import html_product
from app.scraping.types import Scraped

log = logging.getLogger(__name__)


def _walk(obj):
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from _walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk(v)


def parse_jsonld_blocks(blocks: list[str]) -> dict | None:
    """Recebe o texto dos <script type=application/ld+json> e devolve o 1º Product."""
    for raw in blocks:
        try:
            data = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            continue
        for node in _walk(data):
            t = node.get("@type")
            if t == "Product" or (isinstance(t, list) and "Product" in t):
                offers = node.get("offers") or {}
                if isinstance(offers, list):
                    offers = offers[0] if offers else {}
                price = offers.get("price") or offers.get("lowPrice")
                if price is None and isinstance(offers.get("offers"), list) and offers["offers"]:
                    price = offers["offers"][0].get("price")
                image = node.get("image")
                if isinstance(image, list):
                    image = image[0] if image else None
                if isinstance(image, dict):
                    image = image.get("url")
                gtin = (node.get("gtin13") or node.get("gtin") or node.get("gtin12")
                        or node.get("gtin14") or node.get("ean"))
                return {"title": node.get("name"), "price": parse_brl(price),
                        "gtin": str(gtin) if gtin else None, "image": image,
                        "available": "OutOfStock" not in str(offers.get("availability", ""))}
    return None


def scrape_jsonld(b: Browser, site: dict) -> Iterator[Scraped]:
    for entry in site.get("urls", []):
        if isinstance(entry, str):
            url, target, variation_id = entry, None, None
        else:
            url = entry["url"]
            target = entry.get("target_price")
            variation_id = entry.get("variation_id")
        status = "error"
        try:
            page = b.open(url, site.get("wait_for"))
            try:
                blocks = page.locator('script[type="application/ld+json"]').all_inner_texts()
                p = parse_jsonld_blocks(blocks)
                if not (p and p["price"] and p["title"]):
                    # Sem JSON-LD útil (ex.: Amazon): lê o preço do HTML pela spec da loja.
                    p = html_product(page, url) or p
            finally:
                page.close()  # sem isso, cada erro deixava uma aba aberta até o fim do ciclo
            if p and p.get("blocked"):
                log.warning("[%s] página de anti-robô (captcha) em %s; fica para depois", site["name"], url)
            elif p and p["price"] and p["title"] and p["available"]:
                yield Scraped(
                    site["name"], url, p["title"], p["price"], p["gtin"], p["image"],
                    target, variation_id,
                )
                status = "ok"
            elif p and not p["available"]:
                status = "out_of_stock"
                log.info("[%s] sem estoque: %s", site["name"], url)
            else:
                log.warning("[%s] sem Product/preço em %s", site["name"], url)
        except Exception as e:  # noqa: BLE001
            log.error("[%s] erro em %s: %s", site["name"], url, type(e).__name__)
        if status != "ok" and variation_id is not None:
            # Falha também é informação: o Motor 1 conta e desativa a variação quebrada.
            yield Scraped(site["name"], url, "", None, variation_id=variation_id, status=status)
        pause(site)
