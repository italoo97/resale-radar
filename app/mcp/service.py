"""Lógica de negócio do catálogo MCP (sem protocolo MCP)."""
from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app import database as db
from app.database.models import ProductClass, Variation
from app.mcp.schemas import CatalogOut, ListingOut, ProductClassOut, VariationOut

log = logging.getLogger(__name__)


def _sync_catalog_after_write() -> None:
    """Espelha SQLite → Supabase após register_* (no-op se DATABASE_URL vazio)."""
    try:
        from app.sync import sync_to_supabase

        summary = sync_to_supabase(ensure_remote_schema=True)
        if summary.get("skipped"):
            log.debug("mcp catalog sync skipped: %s", summary.get("reason"))
        else:
            log.info("mcp catalog sync: %s", summary.get("counts"))
    except Exception:
        # SQLite já commitou; não falha o register — loga para ops.
        log.exception("mcp catalog sync failed after register")


def register_product_class(name: str) -> ProductClassOut:
    name = (name or "").strip()
    if not name:
        raise ValueError("name é obrigatório")
    with db.connect() as session:
        db.init(session)
        cid = db.create_product_class(session, name)
        out: ProductClassOut = {"id": cid, "name": name, "type": "product_class"}
    _sync_catalog_after_write()
    return out


def register_variation(
    class_id: int, name: str, gtin: str | None = None
) -> VariationOut:
    name = (name or "").strip()
    if not name:
        raise ValueError("name é obrigatório")
    with db.connect() as session:
        db.init(session)
        pc = session.get(ProductClass, class_id)
        if not pc:
            raise ValueError(f"product_class id={class_id} não encontrado")
        vid = db.create_variation(session, class_id, name, gtin)
        out: VariationOut = {
            "id": vid,
            "class_id": class_id,
            "class_name": pc.name,
            "name": name,
            "gtin": gtin,
            "type": "variation",
        }
    _sync_catalog_after_write()
    return out


def register_listing(
    variation_id: int,
    site: str,
    url: str,
    title: str,
    image: str | None = None,
    target_price: float | None = None,
    enabled: bool = True,
) -> ListingOut:
    site = (site or "").strip()
    url = (url or "").strip()
    title = (title or "").strip()
    if not site or not url or not title:
        raise ValueError("site, url e title são obrigatórios")
    from app.security.urls import assert_public_http_url

    assert_public_http_url(url)
    with db.connect() as session:
        db.init(session)
        var = session.get(Variation, variation_id)
        if not var:
            raise ValueError(f"variation id={variation_id} não encontrada")
        existing = db.get_listing_by_url(session, url)
        if existing:
            raise ValueError(f"já existe listing id={existing.id} com url={url}")
        lid = db.create_listing(
            session, variation_id, site, url, title, image, target_price, enabled
        )
        out: ListingOut = {
            "id": lid,
            "variation_id": variation_id,
            "variation_name": var.name,
            "class_id": var.class_id,
            "site": site,
            "url": url,
            "title": title,
            "target_price": target_price,
            "enabled": enabled,
            "type": "listing",
        }
    _sync_catalog_after_write()
    return out


def list_catalog(class_id: int | None = None) -> CatalogOut:
    with db.connect() as session:
        db.init(session)
        q = select(ProductClass).options(
            joinedload(ProductClass.variations).joinedload(Variation.listings)
        )
        if class_id is not None:
            q = q.where(ProductClass.id == class_id)
        classes = session.scalars(q).unique().all()
        out = []
        for c in classes:
            out.append({
                "id": c.id,
                "name": c.name,
                "variations": [
                    {
                        "id": v.id,
                        "name": v.name,
                        "gtin": v.gtin,
                        "listings": [
                            {
                                "id": l.id,
                                "site": l.site,
                                "url": l.url,
                                "title": l.title,
                                "target_price": l.target_price,
                                "last_price": l.last_price,
                                "enabled": bool(l.enabled),
                            }
                            for l in v.listings
                        ],
                    }
                    for v in c.variations
                ],
            })
        return {"classes": out, "count_classes": len(out)}

