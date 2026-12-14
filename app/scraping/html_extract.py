"""Plano B da coleta: preço lido do HTML quando a página não tem JSON-LD de Product.

Cada loja é só um dicionário de seletores (primeiro que achar vence); lojas sem spec usam
o GENERIC (meta tags / microdata). Para uma loja nova, acrescente uma entrada em STORES.

Página de anti-robô (captcha) vira `blocked`: o item conta como erro e entra no backoff
da fila. Nunca tentamos resolver captcha.
"""
from __future__ import annotations

import re

from app.core.pricing import parse_brl

AMAZON = {
    "price": [
        "#corePrice_feature_div .a-price .a-offscreen",
        "#corePriceDisplay_desktop_feature_div .a-price .a-offscreen",
        "#apex_desktop .a-price .a-offscreen",
        ".priceToPay .a-offscreen",
        "#buybox .a-price .a-offscreen",
    ],
    "title": ["#productTitle"],
    "image": ["#landingImage@data-old-hires", "#landingImage@src"],
    "availability": ["#availability"],
    "out_of_stock": ["#outOfStock"],
    "blocked": ['form[action*="validateCaptcha"]'],
}

GENERIC = {
    "price": [
        'meta[property="product:price:amount"]@content',
        'meta[property="og:price:amount"]@content',
        '[itemprop="price"]@content',
        '[itemprop="price"]',
    ],
    "title": ['meta[property="og:title"]@content', "h1"],
    "image": ['meta[property="og:image"]@content'],
    "availability": ['[itemprop="availability"]@href', '[itemprop="availability"]@content'],
    "out_of_stock": [],
    "blocked": [],
}

STORES = {"amazon.com.br": AMAZON}

UNAVAILABLE = re.compile(r"indispon|não disponível|nao disponivel|esgotad|outofstock|soldout", re.I)

# Recebe a spec e devolve o texto/atributo do primeiro seletor que existir em cada campo.
JS_EXTRACT = r"""(spec) => {
  const pick = (list) => {
    for (const s of list || []) {
      const [sel, attr] = s.split('@');
      const n = document.querySelector(sel);
      if (!n) continue;
      const v = attr ? n.getAttribute(attr) : (n.textContent || '');
      if (v && v.trim()) return v.trim().replace(/\s+/g, ' ').slice(0, 500);
    }
    return null;
  };
  const any = (list) => (list || []).some((s) => document.querySelector(s));
  return {
    price: pick(spec.price), title: pick(spec.title), image: pick(spec.image),
    availability: pick(spec.availability), out_of_stock: any(spec.out_of_stock),
    blocked: any(spec.blocked),
  };
}"""


def spec_for(url_or_host: str) -> dict:
    host = re.sub(r"^https?://", "", url_or_host).split("/")[0].lower().removeprefix("www.")
    for domain, spec in STORES.items():
        if host == domain or host.endswith("." + domain):
            return spec
    return GENERIC


def parse_fields(fields: dict) -> dict | None:
    """Campos crus do navegador → mesmo formato do `parse_jsonld_blocks` (ou None)."""
    if fields.get("blocked"):
        return {"title": None, "price": None, "gtin": None, "image": None,
                "available": False, "blocked": True}
    price = parse_brl(fields.get("price"))
    title = fields.get("title")
    if not (price and title):
        return None
    available = not fields.get("out_of_stock") and not UNAVAILABLE.search(fields.get("availability") or "")
    return {"title": title[:300], "price": price, "gtin": None, "image": fields.get("image"),
            "available": available, "blocked": False}


def html_product(page, url: str) -> dict | None:
    return parse_fields(page.evaluate(JS_EXTRACT, spec_for(url)))
