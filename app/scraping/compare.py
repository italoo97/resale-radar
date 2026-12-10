"""Motor 2 — comparação com marketplaces e alertas."""
from __future__ import annotations

import logging

from app import config, database as db, notifications as notifier
from app.core.matching import normalize, same_product
from app.core.pricing import ChannelResult, PriceAssessment, evaluate_channel, to_cents, worth_it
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


def process_candidate(conn, variation_id: int, buy_price: float, assessment: PriceAssessment,
                      markets: list[Marketplace]) -> bool:
    product = db.variation_context(conn, variation_id)
    results = compare(product, buy_price, markets)
    best = results[0] if results else None
    good = worth_it(best, config.MIN_MARGIN_PCT, config.MIN_PROFIT)

    prev = db.recent_alerted_deal(conn, variation_id, config.REALERT_HOURS)
    fresh = prev is None or to_cents(buy_price) < prev.buy_price_cents
    should_alert = fresh and (good or not markets)

    # Grava como `pending`; só vira `sent` depois do envio confirmado.
    # Envio falhou → `failed`, e o dedupe (que só olha `sent`) deixa tentar de novo.
    deal_id = db.insert_deal(conn, variation_id, buy_price, assessment, results, alert=should_alert)
    conn.commit()
    if not should_alert:
        return False

    text = (notifier.format_deal(product, buy_price, assessment, best, results[1:]) if good
            else notifier.format_drop(product, buy_price, assessment))
    # ponytail: o relay/D1 do Worker ainda chama o campo de listing_id; o valor é o id da variação.
    sent = notifier.send(text, listing_id=variation_id, buy_price=buy_price)
    db.set_alert_status(conn, deal_id, "sent" if sent else "failed")
    conn.commit()
    if not sent:
        log.warning("alerta não enviado (variação %s); nova tentativa no próximo ciclo", variation_id)
    return sent
