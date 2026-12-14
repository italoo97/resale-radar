"""Alvos de coleta a partir do catálogo (variações ativas no DB)."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.pricing import to_brl
from app.database.repository import due_variations

DEFAULT_DELAY = [2, 5]  # segundos entre páginas da mesma loja
DEFAULT_MODE = "jsonld"


def due_variation_dicts(session: Session, limit: int) -> list[dict]:
    """Próximo lote da fila de verificação, como alvos do scraper."""
    return [{
        "variation_id": v.id,
        "site": v.store,
        "url": v.url,
        "title": v.title,
        "target_price": to_brl(v.target_price_cents),
    } for v in due_variations(session, limit)]


def as_site_jobs(targets: list[dict]) -> list[dict]:
    """Agrupa alvos por loja no formato consumido por `scrape_all` (jsonld)."""
    by_site: dict[str, list[dict]] = {}
    order: list[str] = []
    for item in targets:
        name = item["site"]
        if name not in by_site:
            by_site[name] = []
            order.append(name)
        by_site[name].append({
            "url": item["url"],
            "target_price": item.get("target_price"),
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
