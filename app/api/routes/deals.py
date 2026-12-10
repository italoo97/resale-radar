from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import auth, get_session
from app.database.models import Deal, Listing, Variation
from app.database.repository import deal_to_dict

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
    return [deal_to_dict(d) for d in session.scalars(q).unique().all()]
