"""Orquestra coleta Playwright (jsonld / list)."""
from __future__ import annotations

from collections.abc import Iterator

from app.scraping.browser import Browser
from app.scraping.jsonld import parse_jsonld_blocks, scrape_jsonld
from app.scraping.list_mode import scrape_list
from app.scraping.types import Scraped

__all__ = ["Scraped", "Browser", "parse_jsonld_blocks", "scrape_jsonld", "scrape_list", "scrape_all"]


def scrape_all(sites: list[dict]) -> Iterator[Scraped]:
    """Gera um item por URL, assim que coletado (o ciclo grava cada um na hora).

    Só modo jsonld → navegador enxuto (só o HTML principal). O modo list (legado) pode
    depender de JavaScript, então carrega a página inteira.
    """
    lean = all(s.get("mode", "jsonld") == "jsonld" for s in sites)
    with Browser(lean=lean) as b:
        for site in sites:
            if not site.get("enabled", True):
                continue
            fn = scrape_jsonld if site.get("mode", "jsonld") == "jsonld" else scrape_list
            yield from fn(b, site)
