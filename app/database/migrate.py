"""Migrações de dados (legado flat `products` → catálogo)."""
from __future__ import annotations

from sqlalchemy import inspect, select, text
from sqlalchemy.orm import Session

from app.database.models import Deal, Listing, PriceHistory, ProductClass, Variation
from app.database.repository import kv_get, kv_set
from app.database.session import now


def migrate_legacy_products(session: Session) -> int:
    """Copia tabela flat `products` (MVP antigo) para o catálogo, se ainda houver."""
    bind = session.get_bind()
    insp = inspect(bind)
    if "products" not in insp.get_table_names():
        return 0
    if kv_get(session, "schema_catalog_v2") == "1":
        return 0

    rows = session.execute(text("SELECT * FROM products")).mappings().all()
    ts = now()
    prod_to_listing: dict[int, int] = {}

    for p in rows:
        existing = session.scalar(select(Listing).where(Listing.url == p["url"]))
        if existing:
            prod_to_listing[p["id"]] = existing.id
            continue
        pc = ProductClass(name=p["title"], created_at=p["created_at"] or ts, updated_at=p["updated_at"] or ts)
        session.add(pc)
        session.flush()
        var = Variation(
            class_id=pc.id, name="default", gtin=p["gtin"],
            created_at=p["created_at"] or ts, updated_at=p["updated_at"] or ts,
        )
        session.add(var)
        session.flush()
        listing = Listing(
            variation_id=var.id, site=p["site"], url=p["url"], title=p["title"],
            image=p["image"], target_price=p["target_price"], last_price=p["last_price"],
            enabled=1, created_at=p["created_at"] or ts, updated_at=p["updated_at"] or ts,
        )
        session.add(listing)
        session.flush()
        prod_to_listing[p["id"]] = listing.id

    tables = set(insp.get_table_names())
    if "price_history_legacy" in tables:
        for h in session.execute(
            text("SELECT product_id, price, seen_at FROM price_history_legacy")
        ).mappings():
            lid = prod_to_listing.get(h["product_id"])
            if lid:
                session.add(PriceHistory(listing_id=lid, price=h["price"], seen_at=h["seen_at"]))
        session.execute(text("DROP TABLE price_history_legacy"))

    if "deals_legacy" in tables:
        for d in session.execute(text("SELECT * FROM deals_legacy")).mappings():
            lid = prod_to_listing.get(d["product_id"])
            if not lid:
                continue
            listing = session.get(Listing, lid)
            session.add(Deal(
                listing_id=lid,
                variation_id=listing.variation_id if listing else None,
                buy_price=d["buy_price"],
                best_channel=d["best_channel"],
                market_price=d["market_price"],
                profit=d["profit"],
                margin=d["margin"],
                details=d["details"],
                alerted=d["alerted"],
                created_at=d["created_at"],
            ))
        session.execute(text("DROP TABLE deals_legacy"))

    kv_set(session, "schema_catalog_v2", "1")
    session.flush()
    return len(prod_to_listing)
