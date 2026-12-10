"""Motor 1 — caçador de quedas de preço."""
from __future__ import annotations

import logging

from app import config, database as db
from app.core.pricing import is_below_normal
from app.scraping.types import Scraped

log = logging.getLogger(__name__)


def hunt(conn, items: list[Scraped]) -> list[tuple[int, float, str]]:
    """Registra preços por listing e devolve candidatos (listing_id, preço, motivo)."""
    candidates = []
    failed = 0
    for it in items:
        # Savepoint por item: um listing com erro não descarta os outros.
        try:
            with conn.begin_nested():
                hit = _observe(conn, it)
        except Exception:  # noqa: BLE001
            failed += 1
            log.exception("motor 1: falha ao registrar %s", it.url)
            continue
        if hit:
            candidates.append(hit)
    conn.commit()
    log.info("motor 1: %d itens, %d candidatos, %d falhas", len(items), len(candidates), failed)
    return candidates


def _observe(conn, it: Scraped) -> tuple[int, float, str] | None:
    if it.listing_id is not None:
        lid = it.listing_id
        db.record_listing_observation(
            conn, lid, it.price, title=it.title, image=it.image, gtin=it.gtin,
        )
        target = it.target_price
        if target is None:
            ctx = db.listing_context(conn, lid)
            target = ctx["target_price"] if ctx else None
    else:
        # Fallback (testes / legado): cria catálogo a partir da URL raspada.
        lid = db.upsert_scraped_listing(
            conn, it.site, it.url, it.title, it.price, it.gtin, it.image, it.target_price,
        )
        target = it.target_price

    hist = db.history_prices(conn, lid, config.HISTORY_DAYS)
    db.add_price(conn, lid, it.price)
    hit, reason = is_below_normal(
        it.price, hist, config.DROP_PCT, config.MIN_HISTORY_POINTS, target,
    )
    return (lid, it.price, reason) if hit else None
