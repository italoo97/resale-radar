from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import auth, get_session
from app.database.models import Listing, PriceHistory, Variation

router = APIRouter(dependencies=[Depends(auth)])


@router.get("/api/products")
def products(limit: int = 200, session: Session = Depends(get_session)):
    """Lista listings (compatível com o portal; catálogo completo via MCP)."""
    rows = session.scalars(
        select(Listing)
        .options(joinedload(Listing.variation).joinedload(Variation.product_class))
        .order_by(Listing.updated_at.desc())
        .limit(limit)
    ).unique().all()
    return [{
        "id": l.id,
        "variation_id": l.variation_id,
        "site": l.site,
        "url": l.url,
        "title": l.title,
        "image": l.image,
        "target_price": l.target_price,
        "last_price": l.last_price,
        "enabled": l.enabled,
        "created_at": l.created_at,
        "updated_at": l.updated_at,
        "variation_name": l.variation.name,
        "gtin": l.variation.gtin,
        "class_name": l.variation.product_class.name,
        "class_id": l.variation.product_class.id,
    } for l in rows]


@router.get("/api/products/{pid}/history")
def history(pid: int, session: Session = Depends(get_session)):
    """Histórico por listing_id."""
    rows = session.scalars(
        select(PriceHistory)
        .where(PriceHistory.listing_id == pid)
        .order_by(PriceHistory.seen_at)
    ).all()
    return [{"price": r.price, "seen_at": r.seen_at} for r in rows]
