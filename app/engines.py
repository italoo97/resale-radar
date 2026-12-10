"""Motor 1 (caçador) e Motor 2 (comparador)."""
import json
import logging
from dataclasses import asdict

import yaml

from . import config, db, notifier
from .marketplaces import Marketplace, all_marketplaces
from .matching import normalize, same_product
from .pricing import ChannelResult, evaluate_channel, is_below_normal, worth_it
from .scraper import Scraped, scrape_all

log = logging.getLogger(__name__)


def load_sites(path: str | None = None) -> list[dict]:
    with open(path or config.SITES_FILE, encoding="utf-8") as f:
        return yaml.safe_load(f).get("sites", [])


# ---------------- Motor 1 ----------------

def hunt(conn, items: list[Scraped]) -> list[tuple[int, float, str]]:
    """Registra preços e devolve candidatos (product_id, preço, motivo)."""
    candidates = []
    for it in items:
        pid = db.upsert_product(conn, it.site, it.url, it.title, it.price, it.gtin, it.image, it.target_price)
        hist = db.history_prices(conn, pid, config.HISTORY_DAYS)
        db.add_price(conn, pid, it.price)
        hit, reason = is_below_normal(it.price, hist, config.DROP_PCT,
                                      config.MIN_HISTORY_POINTS, it.target_price)
        if hit:
            candidates.append((pid, it.price, reason))
    conn.commit()
    log.info("motor 1: %d itens, %d candidatos", len(items), len(candidates))
    return candidates


# ---------------- Motor 2 ----------------

def search_query(title: str, gtin: str | None) -> str:
    if gtin:
        return gtin
    words = normalize(title).split()
    return " ".join(words[:8])  # títulos longos poluem a busca


def compare(product, buy_price: float, markets: list[Marketplace]) -> list[ChannelResult]:
    results = []
    for m in markets:
        try:
            listings = m.search(search_query(product["title"], product["gtin"]))
            if product["gtin"] and not listings:  # GTIN não achou nada: tenta pelo título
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


def process_candidate(conn, pid: int, buy_price: float, reason: str,
                      markets: list[Marketplace]) -> bool:
    product = conn.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
    results = compare(product, buy_price, markets)
    best = results[0] if results else None
    good = worth_it(best, config.MIN_MARGIN_PCT, config.MIN_PROFIT)

    # Sem marketplace configurado, a própria queda já vale alerta (Motor 1 sozinho).
    # Em ambos os casos, só repete se o preço cair mais dentro de REALERT_HOURS.
    prev = db.recent_deal(conn, pid, config.REALERT_HOURS)
    fresh = prev is None or buy_price < prev["buy_price"]
    should_alert = fresh and (good or not markets)

    conn.execute(
        """INSERT INTO deals(product_id,buy_price,best_channel,market_price,profit,margin,details,alerted,created_at)
           VALUES(?,?,?,?,?,?,?,?,?)""",
        (pid, buy_price, best.channel if best else None, best.market_price if best else None,
         best.profit if best else None, best.margin if best else None,
         json.dumps({"reason": reason, "channels": [asdict(r) for r in results]}, ensure_ascii=False),
         1 if should_alert else 0, db.now()))
    conn.commit()

    if should_alert and good:
        notifier.send(notifier.format_deal(product, buy_price, reason, best, results[1:]))
    elif should_alert:
        notifier.send(notifier.format_drop(product, buy_price, reason))
    return should_alert


# ---------------- ciclo completo ----------------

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
