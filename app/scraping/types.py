"""Tipos da coleta."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Scraped:
    site: str
    url: str
    title: str
    price: float | None          # None = coleta falhou (ver `status`)
    gtin: str | None = None
    image: str | None = None
    target_price: float | None = None
    variation_id: int | None = None
    status: str = "ok"           # ok | out_of_stock | error
