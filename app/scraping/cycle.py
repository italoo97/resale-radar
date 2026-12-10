"""Ciclo completo: variações ativas → coleta → hunt → compare."""
from __future__ import annotations

import logging
import threading

from app import database as db
from app.marketplaces import all_marketplaces
from app.scraping.compare import process_candidate
from app.scraping.hunt import hunt
from app.scraping.listings import active_variation_dicts, as_site_jobs
from app.scraping.scraper import Scraped, scrape_all

log = logging.getLogger(__name__)

# Um ciclo por processo, venha de webhook, CLI ou MCP.
# ponytail: lock de processo; com mais de uma máquina, usar o lock do DO como fonte.
CYCLE_LOCK = threading.Lock()


class CycleBusy(RuntimeError):
    """Já existe um ciclo rodando neste processo."""


def run_cycle(sites: list[dict] | None = None, items: list[Scraped] | None = None) -> dict:
    """Um ciclo. Por padrão lê as variações ativas do DB (não `sites.yaml`).

    - `items`: injeta resultados já raspados (testes).
    - `sites`: override legado no formato YAML (fixtures / debug).

    Levanta `CycleBusy` se outro ciclo estiver rodando.
    """
    if not CYCLE_LOCK.acquire(blocking=False):
        raise CycleBusy("ciclo já em andamento")
    try:
        return _run_cycle(sites, items)
    finally:
        CYCLE_LOCK.release()


def _run_cycle(sites: list[dict] | None, items: list[Scraped] | None) -> dict:
    with db.connect() as conn:
        db.init(conn)
        if items is None:
            if sites is None:
                sites = as_site_jobs(active_variation_dicts(conn))
            items = scrape_all(sites) if sites else []
        candidates = hunt(conn, items)
        markets = all_marketplaces(conn)
        alerts = sum(process_candidate(conn, *c, markets) for c in candidates)
    summary = {
        "scraped": len(items),
        "candidates": len(candidates),
        "alerts": alerts,
        "markets": [m.name for m in markets],
    }
    try:
        from app.sync import sync_to_supabase

        summary["sync"] = sync_to_supabase()
    except Exception as e:  # noqa: BLE001
        log.exception("sync supabase falhou: %s", e)
        summary["sync"] = {"skipped": False, "error": str(e)}
    log.info("ciclo: %s", summary)
    return summary
