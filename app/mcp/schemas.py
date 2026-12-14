"""Contrato de saída das tools MCP (vira `outputSchema` + `structuredContent`).

Dinheiro em reais (float, 2 casas); datas ISO-8601 UTC.
"""
from __future__ import annotations

from typing import TypedDict


class ProductOut(TypedDict):
    id: int
    name: str
    created: bool


class VariationOut(TypedDict):
    id: int
    product_id: int
    product_name: str
    name: str
    gtin: str | None
    store: str
    url: str
    title: str
    image_url: str | None
    target_price: float | None
    last_price: float | None
    last_seen_at: str | None
    last_status: str
    consecutive_failures: int
    enabled: bool
    archived: bool
    created_at: str
    updated_at: str


class VariationWriteOut(VariationOut):
    created: bool


class VariationPage(TypedDict):
    items: list[VariationOut]
    next_cursor: str | None


class CatalogVariation(TypedDict):
    id: int
    name: str
    store: str
    url: str
    last_price: float | None
    target_price: float | None
    last_status: str
    enabled: bool


class CatalogProduct(TypedDict):
    id: int
    name: str
    variations: list[CatalogVariation]


class CatalogPage(TypedDict):
    items: list[CatalogProduct]
    next_cursor: str | None


class QuoteOut(TypedDict):
    channel: str
    median_price: float | None
    net: float | None
    profit: float | None
    margin: float
    samples: int
    best_url: str | None


class DealOut(TypedDict, total=False):
    id: int
    variation_id: int
    product_id: int
    product_name: str
    variation_name: str
    title: str
    url: str
    store: str
    image_url: str | None
    buy_price: float | None
    reason_code: str
    reason: str
    normal_price: float | None
    min_price: float | None
    market_price: float | None
    best_channel: str | None
    resale_price: float | None
    profit: float | None
    margin: float | None
    alert_status: str
    alerted_at: str | None
    created_at: str
    quotes: list[QuoteOut]


class DealPage(TypedDict):
    items: list[DealOut]
    next_cursor: str | None


class PricePoint(TypedDict):
    price: float | None
    in_stock: bool
    seen_at: str


class PriceAnalysis(TypedDict):
    current_price: float | None
    verdict: str              # target_price | historic_low | below_normal | below_market | normal | fake_promo | insufficient_history
    reason: str
    normal_price: float | None
    min_price: float | None
    market_price: float | None
    points_in_window: int


class PriceHistoryOut(TypedDict):
    variation: VariationOut
    analysis: PriceAnalysis
    items: list[PricePoint]
    count: int
    truncated: bool


class BulkItem(TypedDict, total=False):
    product: str              # nome do produto principal (criado se não existir)
    name: str                 # variação, ex.: "128GB Preto"
    url: str
    title: str | None
    gtin: str | None
    target_price: float | None


class BulkError(TypedDict):
    code: str
    message: str


class BulkResult(TypedDict, total=False):
    index: int
    ok: bool
    product_id: int
    variation_id: int
    created: bool
    error: BulkError


class BulkOut(TypedDict):
    results: list[BulkResult]
    created: int
    existing: int
    failed: int
    queued_for_check: int     # novas variações que entram na frente da fila de verificação


class QueueOut(TypedDict):
    active: int
    never_checked: int
    due_now: int
    failing: int
    out_of_stock: int
    disabled_by_failures: int
    oldest_due_at: str | None
    last_seen_at: str | None
    checks_per_hour: int
    minutes_to_drain: int


class HuntOut(TypedDict):
    ok: bool
    summary: dict


class TelegramOut(TypedDict):
    ok: bool
    via_worker: bool
