"""Extração de listagens via seletores CSS."""
from __future__ import annotations

import logging
from urllib.parse import urljoin

from app.core.pricing import parse_brl
from app.scraping.browser import Browser, pause
from app.scraping.types import Scraped

log = logging.getLogger(__name__)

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
            try:
                rows = page.evaluate(JS_EXTRACT, [site["item"], site["fields"]])
            finally:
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
        pause(site)
    return out
