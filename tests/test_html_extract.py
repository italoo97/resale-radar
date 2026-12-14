"""Plano B da coleta: preço do HTML (Amazon e lojas sem JSON-LD)."""
from __future__ import annotations

import os

import pytest

from app.scraping.html_extract import AMAZON, GENERIC, JS_EXTRACT, parse_fields, spec_for


def test_spec_by_host():
    assert spec_for("https://www.amazon.com.br/dp/B095FPDFMQ") is AMAZON
    assert spec_for("amazon.com.br") is AMAZON
    assert spec_for("https://www.kabum.com.br/produto/1") is GENERIC
    assert spec_for("https://notamazon.com.br/x") is GENERIC


def test_parse_fields_amazon_like():
    p = parse_fields({"price": "R$223,86", "title": "Torneira Fame", "image": "https://img",
                      "availability": "Em estoque", "out_of_stock": False, "blocked": False})
    assert p == {"title": "Torneira Fame", "price": 223.86, "gtin": None, "image": "https://img",
                 "available": True, "blocked": False}


@pytest.mark.parametrize("availability,oos", [("Não disponível.", False), ("Temporariamente indisponível", False),
                                              ("Em estoque", True), ("https://schema.org/OutOfStock", False)])
def test_parse_fields_unavailable(availability, oos):
    p = parse_fields({"price": "R$ 1.299,90", "title": "X", "availability": availability,
                      "out_of_stock": oos, "blocked": False})
    assert p["price"] == 1299.9 and p["available"] is False


def test_parse_fields_blocked_and_missing():
    assert parse_fields({"blocked": True})["blocked"] is True
    assert parse_fields({"price": None, "title": "X", "blocked": False}) is None
    assert parse_fields({"price": "R$ 10", "title": None, "blocked": False}) is None


AMAZON_HTML = """<html><body>
<span id="productTitle">  Fone   Bluetooth X  </span>
<div id="corePrice_feature_div"><span class="a-price"><span class="a-offscreen">R$179,55</span></span></div>
<img id="landingImage" data-old-hires="https://m.media-amazon.com/x.jpg" src="https://small.jpg">
<div id="availability">Em estoque</div></body></html>"""

CAPTCHA_HTML = '<form action="/errors/validateCaptcha"><input name="field-keywords"></form>'


def _chromium():
    pw = pytest.importorskip("playwright.sync_api")
    p = pw.sync_playwright().start()
    try:
        b = p.chromium.launch(headless=True, executable_path=os.getenv("CHROMIUM_PATH") or None)
    except Exception:  # noqa: BLE001 — sem navegador instalado (ex.: CI): pula
        p.stop()  # senão o loop do Playwright fica vivo e quebra os testes async seguintes
        pytest.skip("Chromium indisponível")
    return p, b


def test_js_extract_on_real_dom():
    p, b = _chromium()
    try:
        page = b.new_page()
        page.set_content(AMAZON_HTML)
        got = parse_fields(page.evaluate(JS_EXTRACT, AMAZON))
        assert got["title"] == "Fone Bluetooth X" and got["price"] == 179.55
        assert got["image"] == "https://m.media-amazon.com/x.jpg" and got["available"] is True
        page.set_content(CAPTCHA_HTML)
        assert parse_fields(page.evaluate(JS_EXTRACT, AMAZON))["blocked"] is True
    finally:
        b.close()
        p.stop()
