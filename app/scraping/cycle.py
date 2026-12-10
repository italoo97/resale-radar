"""Ciclo completo: coleta → hunt → compare."""
from __future__ import annotations

import logging

import yaml

from app import config, database as db
from app.marketplaces import all_marketplaces
from app.scraping.compare import process_candidate
from app.scraping.hunt import hunt
from app.scraping.scraper import Scraped, scrape_all

log = logging.getLogger(__name__)


def load_sites(path: str | None = None) -> list[dict]:
    with open(path or config.SITES_FILE, encoding="utf-8") as f:
        return yaml.safe_load(f).get("sites", [])


def run_cycle(sites: list[dict] | None = None, items: list[Scraped] | None = None) -> dict:
    with db.connect() as conn:
        db.init(conn)
        if items is None:
            items = scrape_all(sites if sites is not None else load_sites())
        candidates = hunt(conn, items)
        markets = all_marketplaces(conn)
        alerts = sum(process_candidate(conn, *c, markets) for c in candidates)
    summary = {"scraped": len(items), "candidates": len(candidates), "alerts": alerts,
               "markets": [m.name for m in markets]}
    log.info("ciclo: %s", summary)
    return summary
