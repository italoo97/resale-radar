"""Lê o cache SQLite local como dicts prontos para upsert."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Deal, Kv, MarketQuote, PriceHistory, Product, Variation
from app.database.session import ago


# Deals mudam de status depois de criados (pending → sent/failed): reenvia a janela recente.
DEALS_RESEND_DAYS = 2


def _rows(session: Session, model, *, after_id: int | None = None, or_where=None) -> list[dict]:
    pk = next(iter(model.__table__.primary_key.columns))
    stmt = select(model).order_by(pk)
    if after_id is not None:
        cond = pk > after_id
        stmt = stmt.where(cond | or_where if or_where is not None else cond)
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

    `after_ids` (ex.: `{"price_history": 10}`) restringe as tabelas grandes
    a `id > watermark` (deals: mais a janela recente, porque o status muda). `kv` (tokens OAuth) só entra com `include_kv=True`
    (backup local/R2); o sync para Supabase nunca exporta `kv`.
    """
    after = after_ids or {}
    payload = {
        "products": _rows(session, Product),
        "variations": _rows(session, Variation),
        "price_history": _rows(session, PriceHistory, after_id=after.get("price_history")),
        "deals": _rows(session, Deal, after_id=after.get("deals"),
                       or_where=Deal.created_at >= ago(days=DEALS_RESEND_DAYS)),
        "market_quotes": _rows(session, MarketQuote, after_id=after.get("market_quotes")),
    }
    if include_kv:
        payload["kv"] = _rows(session, Kv)
    return payload
