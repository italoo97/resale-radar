"""Operações MCP além do catálogo: deals, history, hunt, telegram."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app import config, database as db, notifications as notifier
from app.database.models import Deal, Listing, PriceHistory, Variation
from app.database.repository import deal_to_dict


def list_deals(only_good: bool = True, limit: int = 50) -> dict:
    limit = max(1, min(int(limit), 200))
    with db.connect() as session:
        db.init(session)
        q = (
            select(Deal)
            .options(
                joinedload(Deal.listing)
                .joinedload(Listing.variation)
                .joinedload(Variation.product_class)
            )
            .order_by(Deal.created_at.desc())
            .limit(limit)
        )
        if only_good:
            q = q.where(Deal.alerted == 1)
        rows = [deal_to_dict(d) for d in session.scalars(q).unique().all()]
        return {"deals": rows, "count": len(rows)}


def get_listing_history(listing_id: int) -> dict:
    with db.connect() as session:
        db.init(session)
        listing = session.get(Listing, listing_id)
        if not listing:
            raise ValueError(f"listing_id={listing_id} não existe")
        rows = session.scalars(
            select(PriceHistory)
            .where(PriceHistory.listing_id == listing_id)
            .order_by(PriceHistory.seen_at)
        ).all()
        return {
            "listing_id": listing_id,
            "title": listing.title,
            "url": listing.url,
            "history": [{"price": r.price, "seen_at": r.seen_at} for r in rows],
            "count": len(rows),
        }


def run_hunt_once(*, confirm: bool = False) -> dict:
    """Dispara um ciclo. Guard: MCP_ALLOW_HUNT + confirm=true."""
    if not config.MCP_ALLOW_HUNT:
        raise PermissionError(
            "run_hunt_once desabilitado. Defina MCP_ALLOW_HUNT=1 no ambiente do servidor MCP."
        )
    if not confirm:
        raise ValueError("passe confirm=true para disparar um ciclo (ação custosa)")
    from app.scraping import CycleBusy, run_cycle

    try:
        summary = run_cycle()
    except CycleBusy as e:
        raise ValueError("já existe um ciclo rodando; tente de novo em alguns minutos") from e
    return {"ok": True, "guarded": True, "summary": summary}


def test_telegram() -> dict:
    ok = notifier.send("✅ MCP test_telegram (ofertas)")
    return {"ok": ok, "via_worker": bool(config.TELEGRAM_WORKER_URL)}
