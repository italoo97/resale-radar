"""API do portal. Rode: uvicorn app.api:app --host 0.0.0.0 --port 8000"""
import json
import secrets
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app import config, database as db
from app.database.models import Deal, Listing, PriceHistory, ProductClass, Variation

app = FastAPI(title="Portal de Ofertas")
app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS,
                   allow_methods=["GET"], allow_headers=["*"])
PORTAL = Path(__file__).resolve().parents[2] / "portal" / "index.html"


def auth(x_token: str | None = Header(default=None), token: str | None = Query(default=None)):
    given = (x_token or token or "").encode()
    if config.PORTAL_TOKEN and not secrets.compare_digest(given, config.PORTAL_TOKEN.encode()):
        raise HTTPException(401, "token inválido")


def _conn():
    with db.connect() as session:
        db.init(session)
        yield session


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/")
def portal():
    return FileResponse(PORTAL)


@app.get("/api/deals", dependencies=[Depends(auth)])
def deals(only_good: bool = True, limit: int = 100, session: Session = Depends(_conn)):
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


@app.get("/api/products", dependencies=[Depends(auth)])
def products(limit: int = 200, session: Session = Depends(_conn)):
    """Lista listings (compatível com o portal; catálogo completo virá via MCP)."""
    rows = session.scalars(
        select(Listing)
        .options(joinedload(Listing.variation).joinedload(Variation.product_class))
        .order_by(Listing.updated_at.desc())
        .limit(limit)
    ).unique().all()
    return [{
        "id": l.id,
        "variation_id": l.variation_id,
        "site": l.site,
        "url": l.url,
        "title": l.title,
        "image": l.image,
        "target_price": l.target_price,
        "last_price": l.last_price,
        "enabled": l.enabled,
        "created_at": l.created_at,
        "updated_at": l.updated_at,
        "variation_name": l.variation.name,
        "gtin": l.variation.gtin,
        "class_name": l.variation.product_class.name,
        "class_id": l.variation.product_class.id,
    } for l in rows]


@app.get("/api/products/{pid}/history", dependencies=[Depends(auth)])
def history(pid: int, session: Session = Depends(_conn)):
    """Histórico por listing_id."""
    rows = session.scalars(
        select(PriceHistory)
        .where(PriceHistory.listing_id == pid)
        .order_by(PriceHistory.seen_at)
    ).all()
    return [{"price": r.price, "seen_at": r.seen_at} for r in rows]


@app.get("/api/stats", dependencies=[Depends(auth)])
def stats(session: Session = Depends(_conn)):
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
