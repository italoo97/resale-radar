"""Alvos de coleta a partir do catálogo (listings enabled no DB)."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.database.repository import list_active_listings

DEFAULT_DELAY = [3, 8]
DEFAULT_MODE = "jsonld"


def active_listing_dicts(session: Session) -> list[dict]:
    """Serializa listings ativos para o scraper / hunt."""
    out: list[dict] = []
    for row in list_active_listings(session):
        out.append({
            "listing_id": row.id,
            "variation_id": row.variation_id,
            "site": row.site,
            "url": row.url,
            "title": row.title,
            "target_price": row.target_price,
            "image": row.image,
        })
    return out


def as_site_jobs(listings: list[dict]) -> list[dict]:
    """Agrupa listings por `site` no formato consumido por `scrape_all` (jsonld)."""
    by_site: dict[str, list[dict]] = {}
    order: list[str] = []
    for item in listings:
        name = item["site"]
        if name not in by_site:
            by_site[name] = []
            order.append(name)
        by_site[name].append({
            "url": item["url"],
            "target_price": item.get("target_price"),
            "listing_id": item["listing_id"],
            "variation_id": item["variation_id"],
        })
    return [
        {
            "name": site,
            "mode": DEFAULT_MODE,
            "enabled": True,
            "delay": list(DEFAULT_DELAY),
            "urls": by_site[site],
        }
        for site in order
    ]
