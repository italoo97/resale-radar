"""Coleta de preços nos sites-alvo com Playwright (Chromium headless).

Dois modos por site (definidos em config/sites.yaml):
  - jsonld: abre páginas de produto e lê o schema.org/Product que quase toda loja publica.
            Funciona sem configurar seletores — melhor ponto de partida.
  - list:   abre páginas de listagem/busca/ofertas e extrai cards via seletores CSS.
"""
import json
import logging
import os
import random
import time
from dataclasses import dataclass
from urllib.parse import urljoin

from app.core.pricing import parse_brl

log = logging.getLogger(__name__)
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0 Safari/537.36")


@dataclass
class Scraped:
    site: str
    url: str
    title: str
    price: float
    gtin: str | None = None
    image: str | None = None
    target_price: float | None = None


# ---------- parsing puro (testável sem navegador) ----------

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


# ---------- navegador ----------

class Browser:
    def __enter__(self):
        from playwright.sync_api import sync_playwright  # import tardio: testes não precisam
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(
            headless=True, args=["--no-sandbox"],
            executable_path=os.getenv("CHROMIUM_PATH") or None)
        self.ctx = self._browser.new_context(user_agent=UA, locale="pt-BR",
                                             viewport={"width": 1366, "height": 900})
        # não baixa imagens/fontes: economiza CPU e banda da VM
        self.ctx.route("**/*", lambda r: r.abort()
                       if r.request.resource_type in ("image", "font", "media") else r.continue_())
        return self

    def __exit__(self, *a):
        self._browser.close()
        self._pw.stop()

    def open(self, url: str, wait_for: str | None = None):
        page = self.ctx.new_page()
        page.goto(url, wait_until="domcontentloaded", timeout=45000)
        if wait_for:
            page.wait_for_selector(wait_for, timeout=20000)
        else:
            page.wait_for_timeout(2000)
        return page


def _pause(site_cfg: dict) -> None:
    lo, hi = site_cfg.get("delay", [3, 8])
    time.sleep(random.uniform(lo, hi))


def scrape_jsonld(b: Browser, site: dict) -> list[Scraped]:
    out = []
    for entry in site.get("urls", []):
        url = entry if isinstance(entry, str) else entry["url"]
        target = None if isinstance(entry, str) else entry.get("target_price")
        try:
            page = b.open(url, site.get("wait_for"))
            blocks = page.locator('script[type="application/ld+json"]').all_inner_texts()
            page.close()
            p = parse_jsonld_blocks(blocks)
            if p and p["price"] and p["title"] and p["available"]:
                out.append(Scraped(site["name"], url, p["title"], p["price"], p["gtin"], p["image"], target))
            else:
                log.warning("[%s] sem Product/preço em %s", site["name"], url)
        except Exception as e:  # noqa: BLE001 — um site quebrado não derruba o ciclo
            log.error("[%s] erro em %s: %s", site["name"], url, e)
        _pause(site)
    return out


JS_EXTRACT = """([item, f]) => {
  const pick = (el, spec) => {
    if (!spec) return null;
    const [sel, attr] = spec.split('@');
    const n = sel ? el.querySelector(sel) : el;
    if (!n) return null;
    return attr ? n.getAttribute(attr) : n.textContent.trim();
  };
  return [...document.querySelectorAll(item)].map(el => ({
    title: pick(el, f.title), price: pick(el, f.price),
    link: pick(el, f.link), image: pick(el, f.image)
  }));
}"""


def scrape_list(b: Browser, site: dict) -> list[Scraped]:
    out = []
    for url in site.get("urls", []):
        try:
            page = b.open(url, site.get("wait_for") or site["item"])
            rows = page.evaluate(JS_EXTRACT, [site["item"], site["fields"]])
            page.close()
            for r in rows:
                price = parse_brl(r.get("price"))
                if not (price and r.get("title") and r.get("link")):
                    continue
                out.append(Scraped(site["name"], urljoin(url, r["link"]), r["title"], price,
                                   image=urljoin(url, r["image"]) if r.get("image") else None))
            log.info("[%s] %d itens em %s", site["name"], len(rows), url)
        except Exception as e:  # noqa: BLE001
            log.error("[%s] erro em %s: %s", site["name"], url, e)
        _pause(site)
    return out


def scrape_all(sites: list[dict]) -> list[Scraped]:
    results: list[Scraped] = []
    with Browser() as b:
        for site in sites:
            if not site.get("enabled", True):
                continue
            fn = scrape_jsonld if site.get("mode", "jsonld") == "jsonld" else scrape_list
            results.extend(fn(b, site))
    return results
