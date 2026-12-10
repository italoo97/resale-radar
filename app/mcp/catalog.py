"""MCP stdio — cadastro do catálogo (class → variation → listing).

Rode:  python -m app.mcp
Tools: register_product_class, register_variation, register_listing, list_catalog
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from mcp.server.mcpserver import MCPServer

from app import database as db
from app.database.models import ProductClass, Variation

mcp = MCPServer(
    name="ofertas-catalog",
    instructions=(
        "Cadastro do catálogo de ofertas: product_class → variation → listing. "
        "Use register_* para criar e list_catalog para inspecionar. "
        "O scraper (próximo passo) só monitora listings registrados."
    ),
)


def register_product_class_impl(name: str) -> dict[str, Any]:
    name = (name or "").strip()
    if not name:
        raise ValueError("name é obrigatório")
    with db.connect() as session:
        db.init(session)
        cid = db.create_product_class(session, name)
        return {"id": cid, "name": name, "type": "product_class"}


def register_variation_impl(
    class_id: int, name: str, gtin: str | None = None
) -> dict[str, Any]:
    name = (name or "").strip()
    if not name:
        raise ValueError("name é obrigatório")
    with db.connect() as session:
        db.init(session)
        pc = session.get(ProductClass, class_id)
        if not pc:
            raise ValueError(f"product_class id={class_id} não encontrado")
        vid = db.create_variation(session, class_id, name, gtin)
        return {
            "id": vid,
            "class_id": class_id,
            "class_name": pc.name,
            "name": name,
            "gtin": gtin,
            "type": "variation",
        }


def register_listing_impl(
    variation_id: int,
    site: str,
    url: str,
    title: str,
    image: str | None = None,
    target_price: float | None = None,
    enabled: bool = True,
) -> dict[str, Any]:
    site = (site or "").strip()
    url = (url or "").strip()
    title = (title or "").strip()
    if not site or not url or not title:
        raise ValueError("site, url e title são obrigatórios")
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
        return {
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


def list_catalog_impl(class_id: int | None = None) -> dict[str, Any]:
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


@mcp.tool(name="register_product_class", description="Cria uma classe de produto (ex.: PlayStation 5).")
def register_product_class(name: str) -> dict[str, Any]:
    """Registra product_class. Retorna {id, name}."""
    return register_product_class_impl(name)


@mcp.tool(name="register_variation", description="Cria variação dentro de uma classe (ex.: 1TB).")
def register_variation(class_id: int, name: str, gtin: str | None = None) -> dict[str, Any]:
    """Registra variation ligada a class_id. gtin opcional."""
    return register_variation_impl(class_id, name, gtin)


@mcp.tool(
    name="register_listing",
    description="Cadastra URL/loja a monitorar para uma variação (Amazon, Extra, ML...).",
)
def register_listing(
    variation_id: int,
    site: str,
    url: str,
    title: str,
    image: str | None = None,
    target_price: float | None = None,
    enabled: bool = True,
) -> dict[str, Any]:
    """Registra listing (URL por loja). URL deve ser única."""
    return register_listing_impl(
        variation_id, site, url, title, image, target_price, enabled
    )


@mcp.tool(name="list_catalog", description="Lista classes → variações → listings do catálogo.")
def list_catalog(class_id: int | None = None) -> dict[str, Any]:
    """Espelha o catálogo. Filtre por class_id se quiser uma família só."""
    return list_catalog_impl(class_id)


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
