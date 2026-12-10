"""Motor 1 — o preço atual está baixo de verdade ou é só "promoção"?"""
from __future__ import annotations

import logging

from app import config, database as db
from app.core.pricing import PriceAssessment, assess_price
from app.scraping.types import Scraped

log = logging.getLogger(__name__)

Candidate = tuple[int, float, PriceAssessment]  # (variation_id, preço, avaliação)


def hunt(conn, items: list[Scraped]) -> list[Candidate]:
    """Registra preços/falhas por variação e devolve os candidatos a deal."""
    candidates: list[Candidate] = []
    failed = 0
    for it in items:
        # Savepoint por item: uma variação com erro não descarta as outras.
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


def _observe(conn, it: Scraped) -> Candidate | None:
    if it.price is None:
        if it.variation_id is not None:
            v = db.record_failure(conn, it.variation_id, it.status)
            if not v.enabled:
                log.warning("variação %s desativada após %d falhas: %s",
                            v.id, v.consecutive_failures, v.url)
        return None

    if it.variation_id is not None:
        v = db.record_observation(conn, it.variation_id, it.price,
                                  title=it.title, image_url=it.image, gtin=it.gtin)
    else:
        # Legado/testes: cria produto + variação a partir da URL raspada.
        v = db.upsert_scraped(conn, it.url, it.title, gtin=it.gtin, image_url=it.image,
                              target_price=it.target_price)
        db.record_observation(conn, v.id, it.price, title=it.title, image_url=it.image, gtin=it.gtin)

    target = it.target_price if it.target_price is not None else (
        v.target_price_cents / 100 if v.target_price_cents else None)
    history = db.history_prices(conn, v.id, config.HISTORY_DAYS)  # antes de gravar a coleta atual
    market = db.sibling_prices(conn, v, config.MARKET_FRESH_DAYS)
    db.add_price(conn, v.id, it.price)

    a = assess_price(it.price, history, drop_pct=config.DROP_PCT,
                     min_points=config.MIN_HISTORY_POINTS, target_price=target,
                     market_prices=market)
    if a.fake_promo:
        log.info("promoção falsa ignorada: %s — %s", v.url, a.reason)
    return (v.id, it.price, a) if a.hit else None
