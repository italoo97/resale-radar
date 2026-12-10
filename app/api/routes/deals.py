from __future__ import annotations

import json

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import auth, get_session
from app.database.models import Deal, Listing, Variation

router = APIRouter(dependencies=[Depends(auth)])


@router.get("/api/deals")
def deals(only_good: bool = True, limit: int = 100, session: Session = Depends(get_session)):
    q = (
        select(Deal)
        .options(
            joinedload(Deal.listing).joinedload(Listing.variation).joinedload(Variation.product_class)
        )
        .order_by(Deal.created_at.desc())
        .limit(limit)
    )
    if only_good:
        q = q.where(Deal.alerted == 1)
    out = []
    for d in session.scalars(q).unique().all():
        l = d.listing
        v = l.variation
        c = v.product_class
        out.append({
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
        })
    return out
