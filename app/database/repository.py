"""CRUD / queries do catálogo e deals."""
from __future__ import annotations

import json

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import Deal, Kv, Listing, PriceHistory, ProductClass, Variation
from app.database.session import ago, now


def create_product_class(session: Session, name: str) -> int:
    ts = now()
    obj = ProductClass(name=name, created_at=ts, updated_at=ts)
    session.add(obj)
    session.flush()
    return obj.id


def create_variation(session: Session, class_id: int, name: str, gtin: str | None = None) -> int:
    ts = now()
    obj = Variation(class_id=class_id, name=name, gtin=gtin, created_at=ts, updated_at=ts)
    session.add(obj)
    session.flush()
    return obj.id


def create_listing(session: Session, variation_id: int, site: str, url: str, title: str,
                   image: str | None = None, target_price: float | None = None,
                   enabled: bool = True) -> int:
    ts = now()
    obj = Listing(
        variation_id=variation_id, site=site, url=url, title=title, image=image,
        target_price=target_price, last_price=None, enabled=1 if enabled else 0,
        created_at=ts, updated_at=ts,
    )
    session.add(obj)
    session.flush()
    return obj.id


def get_listing_by_url(session: Session, url: str) -> Listing | None:
    return session.scalar(select(Listing).where(Listing.url == url))


def list_active_listings(session: Session) -> list[Listing]:
    """Listings com enabled=1 (fonte do ciclo do scraper)."""
    return list(
        session.scalars(
            select(Listing).where(Listing.enabled == 1).order_by(Listing.id)
        ).all()
    )


def record_listing_observation(
    session: Session,
    listing_id: int,
    price: float,
    *,
    title: str | None = None,
    image: str | None = None,
    gtin: str | None = None,
) -> None:
    """Atualiza last_price / metadados de um listing já cadastrado (sem criar catálogo)."""
    listing = session.get(Listing, listing_id)
    if listing is None:
        raise ValueError(f"listing_id={listing_id} não existe")
    ts = now()
    listing.last_price = price
    listing.updated_at = ts
    if title:
        listing.title = title
    if image is not None:
        listing.image = image
    if gtin and listing.variation.gtin is None:
        listing.variation.gtin = gtin
        listing.variation.updated_at = ts
    session.flush()


def listing_context(session: Session, listing_id: int) -> dict | None:
    """Listing + variation + class como dict (Motor 2 / Telegram)."""
    listing = session.get(Listing, listing_id)
    if not listing:
        return None
    var = listing.variation
    cls = var.product_class
    return {
        "id": listing.id,
        "variation_id": listing.variation_id,
        "site": listing.site,
        "url": listing.url,
        "title": listing.title,
        "image": listing.image,
        "target_price": listing.target_price,
        "last_price": listing.last_price,
        "enabled": listing.enabled,
        "variation_name": var.name,
        "gtin": var.gtin,
        "class_name": cls.name,
        "class_id": cls.id,
    }


def upsert_scraped_listing(session: Session, site: str, url: str, title: str, price: float,
                           gtin: str | None = None, image: str | None = None,
                           target_price: float | None = None) -> int:
    ts = now()
    row = get_listing_by_url(session, url)
    if row:
        row.title = title
        if image is not None:
            row.image = image
        if target_price is not None and row.target_price is None:
            row.target_price = target_price
        row.last_price = price
        row.updated_at = ts
        if gtin and row.variation.gtin is None:
            row.variation.gtin = gtin
            row.variation.updated_at = ts
        session.flush()
        return row.id

    class_id = create_product_class(session, title)
    variation_id = create_variation(session, class_id, "default", gtin)
    lid = create_listing(session, variation_id, site, url, title, image, target_price, enabled=True)
    listing = session.get(Listing, lid)
    assert listing is not None
    listing.last_price = price
    listing.updated_at = ts
    session.flush()
    return lid


def history_prices(session: Session, listing_id: int, days: int) -> list[float]:
    rows = session.scalars(
        select(PriceHistory.price)
        .where(PriceHistory.listing_id == listing_id, PriceHistory.seen_at >= ago(days=days))
        .order_by(PriceHistory.seen_at)
    ).all()
    return list(rows)


def add_price(session: Session, listing_id: int, price: float) -> None:
    session.add(PriceHistory(listing_id=listing_id, price=price, seen_at=now()))
    session.flush()


def recent_deal(session: Session, listing_id: int, hours: int) -> Deal | None:
    return session.scalar(
        select(Deal)
        .where(
            Deal.listing_id == listing_id,
            Deal.alerted == 1,
            Deal.created_at >= ago(hours=hours),
        )
        .order_by(Deal.created_at.desc())
        .limit(1)
    )


def insert_deal(session: Session, listing_id: int, variation_id: int | None, buy_price: float,
                best_channel, market_price, profit, margin, details: str, alerted: int) -> int:
    deal = Deal(
        listing_id=listing_id,
        variation_id=variation_id,
        buy_price=buy_price,
        best_channel=best_channel,
        market_price=market_price,
        profit=profit,
        margin=margin,
        details=details,
        alerted=alerted,
        created_at=now(),
    )
    session.add(deal)
    session.flush()
    return deal.id


def mark_deal_alerted(session: Session, deal_id: int) -> None:
    deal = session.get(Deal, deal_id)
    if deal is not None:
        deal.alerted = 1
        session.flush()


def kv_get(session: Session, key: str) -> str | None:
    row = session.get(Kv, key)
    return row.value if row else None


def kv_set(session: Session, key: str, value: str) -> None:
    row = session.get(Kv, key)
    if row:
        row.value = value
    else:
        session.add(Kv(key=key, value=value))
    session.flush()


def count_table(session: Session, model) -> int:
    return int(session.scalar(select(func.count()).select_from(model)) or 0)


def deal_to_dict(d: Deal) -> dict:
    """Serializa um Deal com listing/variation já carregados (joinedload)."""
    l = d.listing
    v = l.variation
    c = v.product_class
    return {
        "id": d.id,
        "listing_id": d.listing_id,
        "variation_id": d.variation_id,
        "buy_price": d.buy_price,
        "best_channel": d.best_channel,
        "market_price": d.market_price,
        "profit": d.profit,
        "margin": d.margin,
        "details": json.loads(d.details or "{}"),
        "alerted": d.alerted,
        "created_at": d.created_at,
        "title": l.title,
        "url": l.url,
        "site": l.site,
        "image": l.image,
        "variation_name": v.name,
        "class_name": c.name,
    }
