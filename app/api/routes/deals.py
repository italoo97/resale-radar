from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import auth, get_session
from app.database.models import Deal
from app.database.repository import DEAL_LOAD, deal_to_dict

router = APIRouter(dependencies=[Depends(auth)])


@router.get("/api/deals")
def deals(only_good: bool = True, limit: int = Query(100, ge=1, le=500),
          session: Session = Depends(get_session)):
    q = select(Deal).options(*DEAL_LOAD).order_by(Deal.created_at.desc()).limit(limit)
    if only_good:
        q = q.where(Deal.alert_status == "sent")
    return [deal_to_dict(d) for d in session.scalars(q).all()]
