"""Orquestra coleta Playwright (jsonld / list)."""
from __future__ import annotations

from app.scraping.browser import Browser
from app.scraping.jsonld import parse_jsonld_blocks, scrape_jsonld
from app.scraping.list_mode import scrape_list
from app.scraping.types import Scraped

__all__ = ["Scraped", "Browser", "parse_jsonld_blocks", "scrape_jsonld", "scrape_list", "scrape_all"]


def scrape_all(sites: list[dict]) -> list[Scraped]:
    results: list[Scraped] = []
    with Browser() as b:
        for site in sites:
            if not site.get("enabled", True):
                continue
            fn = scrape_jsonld if site.get("mode", "jsonld") == "jsonld" else scrape_list
            results.extend(fn(b, site))
    return results
