from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import auth, get_session
from app.database.models import Deal, Listing, PriceHistory, ProductClass, Variation

router = APIRouter(dependencies=[Depends(auth)])


@router.get("/api/stats")
def stats(session: Session = Depends(get_session)):
    def cnt(model, *where):
        q = select(func.count()).select_from(model)
        for w in where:
            q = q.where(w)
        return int(session.scalar(q) or 0)

    return {
        "products": cnt(Listing),
        "classes": cnt(ProductClass),
        "variations": cnt(Variation),
        "prices": cnt(PriceHistory),
        "deals": cnt(Deal, Deal.alerted == 1),
        "last_seen": session.scalar(select(func.max(PriceHistory.seen_at))),
    }
