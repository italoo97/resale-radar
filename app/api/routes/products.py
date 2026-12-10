"""Variações monitoradas (o portal chama de "produtos") e o histórico de preço."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import auth, get_session
from app.database.models import Variation
from app.database.repository import history_page, variation_to_dict

router = APIRouter(dependencies=[Depends(auth)])


@router.get("/api/products")
def products(limit: int = Query(200, ge=1, le=1000), session: Session = Depends(get_session)):
    rows = session.scalars(
        select(Variation)
        .options(selectinload(Variation.product))
        .where(Variation.archived_at.is_(None))
        .order_by(Variation.updated_at.desc())
        .limit(limit)
    ).all()
    return [variation_to_dict(v) for v in rows]


@router.get("/api/products/{variation_id}/history")
def history(variation_id: int, days: int = Query(90, ge=1, le=3650),
            limit: int = Query(500, ge=1, le=1000), session: Session = Depends(get_session)):
    """Do mais novo para o mais antigo; `truncated=true` se houver mais pontos na janela."""
    if session.get(Variation, variation_id) is None:
        raise HTTPException(404, "variação não encontrada")
    return history_page(session, variation_id, days=days, limit=limit)
