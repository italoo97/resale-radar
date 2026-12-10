"""Schemas de resposta das tools MCP de catálogo."""
from __future__ import annotations

from typing import TypedDict


class ProductClassOut(TypedDict):
    id: int
    name: str
    type: str


class VariationOut(TypedDict):
    id: int
    class_id: int
    class_name: str
    name: str
    gtin: str | None
    type: str


class ListingOut(TypedDict):
    id: int
    variation_id: int
    variation_name: str
    class_id: int
    site: str
    url: str
    title: str
    target_price: float | None
    enabled: bool
    type: str


class ListingNode(TypedDict):
    id: int
    site: str
    url: str
    title: str
    target_price: float | None
    last_price: float | None
    enabled: bool


class VariationNode(TypedDict):
    id: int
    name: str
    gtin: str | None
    listings: list[ListingNode]


class ClassNode(TypedDict):
    id: int
    name: str
    variations: list[VariationNode]


class CatalogOut(TypedDict):
    classes: list[ClassNode]
    count_classes: int
