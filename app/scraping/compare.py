"""Motor 2 — comparação com marketplaces e alertas."""
from __future__ import annotations

import json
import logging
from dataclasses import asdict

from app import config, database as db, notifications as notifier
from app.core.matching import normalize, same_product
from app.core.pricing import ChannelResult, evaluate_channel, worth_it
from app.marketplaces import Marketplace

log = logging.getLogger(__name__)


def search_query(title: str, gtin: str | None) -> str:
    if gtin:
        return gtin
    words = normalize(title).split()
    return " ".join(words[:8])


def compare(product, buy_price: float, markets: list[Marketplace]) -> list[ChannelResult]:
    results = []
    for m in markets:
        try:
            listings = m.search(search_query(product["title"], product["gtin"]))
            if product["gtin"] and not listings:
                listings = m.search(search_query(product["title"], None))
        except Exception as e:  # noqa: BLE001
            log.error("%s falhou: %s", m.name, e)
            continue
        prices = [l.price for l in listings
                  if same_product(product["title"], product["gtin"], l.title, l.gtin, config.MATCH_THRESHOLD)]
        r = evaluate_channel(m.name, buy_price, prices, m.fee_pct, m.fixed_fee, config.SHIPPING_COST)
        if r:
            results.append(r)
    return sorted(results, key=lambda r: r.profit, reverse=True)


def process_candidate(conn, listing_id: int, buy_price: float, reason: str,
                      markets: list[Marketplace]) -> bool:
    product = db.listing_context(conn, listing_id)
    results = compare(product, buy_price, markets)
    best = results[0] if results else None
    good = worth_it(best, config.MIN_MARGIN_PCT, config.MIN_PROFIT)

    prev = db.recent_deal(conn, listing_id, config.REALERT_HOURS)
    fresh = prev is None or buy_price < prev.buy_price
    should_alert = fresh and (good or not markets)

    # Grava como não alertado; só marca depois do envio confirmado.
    # Se o envio falhar, o dedupe não bloqueia a nova tentativa no próximo ciclo.
    deal_id = db.insert_deal(
        conn, listing_id, product["variation_id"], buy_price,
        best.channel if best else None, best.market_price if best else None,
        best.profit if best else None, best.margin if best else None,
        json.dumps({"reason": reason, "channels": [asdict(r) for r in results]}, ensure_ascii=False),
        0,
    )
    conn.commit()
    if not should_alert:
        return False

    text = (notifier.format_deal(product, buy_price, reason, best, results[1:]) if good
            else notifier.format_drop(product, buy_price, reason))
    sent = notifier.send(text, listing_id=listing_id, buy_price=buy_price)
    if sent:
        db.mark_deal_alerted(conn, deal_id)
        conn.commit()
    else:
        log.warning("alerta não enviado (listing %s); nova tentativa no próximo ciclo", listing_id)
    return sent
