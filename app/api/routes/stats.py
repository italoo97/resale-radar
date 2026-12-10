from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import auth, get_session
from app.database.models import Deal, PriceHistory, Product, Variation

router = APIRouter(dependencies=[Depends(auth)])


@router.get("/api/stats")
def stats(session: Session = Depends(get_session)):
    def cnt(model, *where):
        q = select(func.count()).select_from(model)
        for w in where:
            q = q.where(w)
        return int(session.scalar(q) or 0)

    return {
        "products": cnt(Product, Product.archived_at.is_(None)),
        "variations": cnt(Variation, Variation.archived_at.is_(None)),
        "variations_failing": cnt(Variation, Variation.last_status == "error"),
        "prices": cnt(PriceHistory),
        "deals": cnt(Deal, Deal.alert_status == "sent"),
        "last_seen": session.scalar(select(func.max(PriceHistory.seen_at))),
    }
