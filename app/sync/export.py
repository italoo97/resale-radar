"""Lê o cache SQLite local como dicts prontos para upsert."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Deal, Kv, Listing, PriceHistory, ProductClass, Variation


def _rows(session: Session, model, *, after_id: int | None = None) -> list[dict]:
    pk = next(iter(model.__table__.primary_key.columns))
    stmt = select(model).order_by(pk)
    if after_id is not None:
        stmt = stmt.where(pk > after_id)
    out: list[dict] = []
    for obj in session.scalars(stmt).all():
        out.append({c.name: getattr(obj, c.name) for c in model.__table__.columns})
    return out


def export_catalog(
    session: Session,
    *,
    after_ids: dict[str, int] | None = None,
    include_kv: bool = False,
) -> dict[str, list[dict]]:
    """Snapshot do catálogo + deals (ordem de FK).

    `after_ids` (ex.: `{"price_history": 10}`) restringe tabelas append-only
    a `id > watermark`. `kv` (tokens OAuth) só entra com `include_kv=True`
    (backup local/R2); o sync para Supabase nunca exporta `kv`.
    """
    after = after_ids or {}
    payload = {
        "product_classes": _rows(session, ProductClass),
        "variations": _rows(session, Variation),
        "listings": _rows(session, Listing),
        "price_history": _rows(
            session, PriceHistory, after_id=after.get("price_history")
        ),
        "deals": _rows(session, Deal, after_id=after.get("deals")),
    }
    if include_kv:
        payload["kv"] = _rows(session, Kv)
    return payload
