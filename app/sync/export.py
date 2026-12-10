"""Lê o cache SQLite local como dicts prontos para upsert."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Deal, Kv, Listing, PriceHistory, ProductClass, Variation


def _rows(session: Session, model) -> list[dict]:
    pk = next(iter(model.__table__.primary_key.columns))
    out: list[dict] = []
    for obj in session.scalars(select(model).order_by(pk)).all():
        out.append({c.name: getattr(obj, c.name) for c in model.__table__.columns})
    return out


def export_catalog(session: Session) -> dict[str, list[dict]]:
    """Snapshot completo do catálogo + deals + kv (ordem de FK)."""
    return {
        "product_classes": _rows(session, ProductClass),
        "variations": _rows(session, Variation),
        "listings": _rows(session, Listing),
        "price_history": _rows(session, PriceHistory),
        "deals": _rows(session, Deal),
        "kv": _rows(session, Kv),
    }
