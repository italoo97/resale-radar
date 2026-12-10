"""API do portal. Rode: uvicorn app.api:app --host 0.0.0.0 --port 8000"""
import json
import secrets
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from . import config, db

app = FastAPI(title="Portal de Ofertas")
app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS,
                   allow_methods=["GET"], allow_headers=["*"])
PORTAL = Path(__file__).resolve().parent.parent / "portal" / "index.html"


def auth(x_token: str | None = Header(default=None), token: str | None = Query(default=None)):
    given = (x_token or token or "").encode()
    if config.PORTAL_TOKEN and not secrets.compare_digest(given, config.PORTAL_TOKEN.encode()):
        raise HTTPException(401, "token inválido")


def _conn():
    with db.connect() as conn:
        db.init(conn)
        yield conn


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/")
def portal():
    return FileResponse(PORTAL)


@app.get("/api/deals", dependencies=[Depends(auth)])
def deals(only_good: bool = True, limit: int = 100, conn=Depends(_conn)):
    sql = """SELECT d.*, l.title, l.url, l.site, l.image,
                    v.name AS variation_name, c.name AS class_name
             FROM deals d
             JOIN listings l ON l.id=d.listing_id
             JOIN variations v ON v.id=l.variation_id
             JOIN product_classes c ON c.id=v.class_id
             {where}
             ORDER BY d.created_at DESC LIMIT ?"""
    rows = conn.execute(
        sql.format(where="WHERE d.alerted=1" if only_good else ""), (limit,)
    ).fetchall()
    return [{**dict(r), "details": json.loads(r["details"] or "{}")} for r in rows]


@app.get("/api/products", dependencies=[Depends(auth)])
def products(limit: int = 200, conn=Depends(_conn)):
    """Lista listings (compatível com o portal; catálogo completo virá via MCP)."""
    rows = conn.execute(
        """SELECT l.*, v.name AS variation_name, v.gtin, c.name AS class_name, c.id AS class_id
           FROM listings l
           JOIN variations v ON v.id=l.variation_id
           JOIN product_classes c ON c.id=v.class_id
           ORDER BY l.updated_at DESC LIMIT ?""",
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


@app.get("/api/products/{pid}/history", dependencies=[Depends(auth)])
def history(pid: int, conn=Depends(_conn)):
    """Histórico por listing_id."""
    rows = conn.execute(
        "SELECT price, seen_at FROM price_history WHERE listing_id=? ORDER BY seen_at",
        (pid,),
    ).fetchall()
    return [dict(r) for r in rows]


@app.get("/api/stats", dependencies=[Depends(auth)])
def stats(conn=Depends(_conn)):
    q = lambda s: conn.execute(s).fetchone()[0]  # noqa: E731
    return {"products": q("SELECT COUNT(*) FROM listings"),
            "classes": q("SELECT COUNT(*) FROM product_classes"),
            "variations": q("SELECT COUNT(*) FROM variations"),
            "prices": q("SELECT COUNT(*) FROM price_history"),
            "deals": q("SELECT COUNT(*) FROM deals WHERE alerted=1"),
            "last_seen": q("SELECT MAX(seen_at) FROM price_history")}
