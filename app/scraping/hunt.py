"""Motor 1 — caçador de quedas de preço."""
from __future__ import annotations

import logging

from app import config, database as db
from app.core.pricing import is_below_normal
from app.scraping.types import Scraped

log = logging.getLogger(__name__)


def hunt(conn, items: list[Scraped]) -> list[tuple[int, float, str]]:
    """Registra preços e devolve candidatos (listing_id, preço, motivo)."""
    candidates = []
    for it in items:
        lid = db.upsert_product(conn, it.site, it.url, it.title, it.price, it.gtin, it.image, it.target_price)
        hist = db.history_prices(conn, lid, config.HISTORY_DAYS)
        db.add_price(conn, lid, it.price)
        hit, reason = is_below_normal(it.price, hist, config.DROP_PCT,
                                      config.MIN_HISTORY_POINTS, it.target_price)
        if hit:
            candidates.append((lid, it.price, reason))
    conn.commit()
    log.info("motor 1: %d itens, %d candidatos", len(items), len(candidates))
    return candidates
