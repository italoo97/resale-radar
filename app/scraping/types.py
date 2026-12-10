"""Tipos da coleta."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Scraped:
    site: str
    url: str
    title: str
    price: float
    gtin: str | None = None
    image: str | None = None
    target_price: float | None = None
