"""Ciclo completo: variações ativas → coleta → hunt → compare."""
from __future__ import annotations

import json
import logging
import os
import signal
import subprocess
import sys
import threading

from app import config, database as db
from app.marketplaces import all_marketplaces
from app.scraping.compare import process_candidate
from app.scraping.hunt import hunt
from app.scraping.listings import due_variation_dicts, as_site_jobs
from app.scraping.scraper import Scraped, scrape_all

log = logging.getLogger(__name__)

# Um ciclo por processo, venha de webhook, CLI ou MCP.
# ponytail: lock de processo; com mais de uma máquina, usar o lock do DO como fonte.
CYCLE_LOCK = threading.Lock()


class CycleBusy(RuntimeError):
    """Já existe um ciclo rodando neste processo."""


def _cycle_cmd() -> list[str]:
    return [sys.executable, "-m", "app.cli", "hunt-once"]


def run_cycle_isolated(timeout_s: int | None = None) -> dict:
    """Roda um ciclo num **processo filho** com tempo máximo.

    Se o Chromium travar ou vazar memória, quem morre é o filho (e todos os netos, via
    grupo de processos), não a API: a memória volta e o lock é liberado. Levanta `CycleBusy`
    se já houver um ciclo rodando neste processo.
    """
    timeout_s = timeout_s or config.CYCLE_TIMEOUT_MIN * 60
    if not CYCLE_LOCK.acquire(blocking=False):
        raise CycleBusy("ciclo já em andamento")
    try:
        proc = subprocess.Popen(_cycle_cmd(), stdout=subprocess.PIPE, text=True,
                                start_new_session=True)
        try:
            out, _ = proc.communicate(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)  # filho + Chromium + driver do Playwright
            proc.communicate()
            log.error("ciclo passou de %ds e foi encerrado (processo e Chromium mortos)", timeout_s)
            return {"ok": False, "error": "timeout", "timeout_s": timeout_s}
        if proc.returncode != 0:
            log.error("ciclo terminou com código %s", proc.returncode)
            return {"ok": False, "error": f"exit {proc.returncode}"}
        last = (out or "").strip().splitlines()[-1:] or ["{}"]
        try:
            return json.loads(last[0])
        except ValueError:
            return {"ok": True, "raw": last[0][:500]}
    finally:
        CYCLE_LOCK.release()


def run_cycle(sites: list[dict] | None = None, items: list[Scraped] | None = None) -> dict:
    """Um lote da fila: as `CHECK_BATCH_SIZE` variações mais atrasadas (não `sites.yaml`).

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
                due = due_variation_dicts(conn, config.CHECK_BATCH_SIZE)
                db.lease(conn, [d["variation_id"] for d in due], config.CYCLE_TIMEOUT_MIN + 5)
                conn.commit()
                sites = as_site_jobs(due)
            items = scrape_all(sites) if sites else []
        # Grava cada item assim que coletado: se o lote for morto, o que já veio fica salvo.
        scraped, candidates = 0, []
        for it in items:
            scraped += 1
            candidates += hunt(conn, [it])
        markets = all_marketplaces(conn)
        alerts = sum(process_candidate(conn, *c, markets) for c in candidates)
    summary = {
        "scraped": scraped,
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
