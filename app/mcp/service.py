"""Catálogo via MCP: produto → variação (loja + link + preço-alvo). Sem protocolo aqui."""
from __future__ import annotations

import logging
import threading

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app import database as db
from app.core.matching import clean_gtin
from app.database.models import Product, Variation
import json

from mcp.server.mcpserver.exceptions import ToolError

from app.mcp.contract import actor, clamp_limit, fail, parse_cursor
from app.mcp.schemas import BulkItem, BulkOut, CatalogPage, ProductOut, QueueOut, VariationPage, VariationWriteOut
from app.security.urls import assert_public_http_url

log = logging.getLogger(__name__)
_sync_lock = threading.Lock()


def _sync_in_background() -> None:
    """Espelha SQLite → Supabase depois de uma escrita, sem segurar a resposta da tool.

    Single-flight: se já houver um sync rodando, este é pulado (o próximo ciclo cobre).
    """
    if not _sync_lock.acquire(blocking=False):
        return

    def run() -> None:
        try:
            from app.sync import sync_to_supabase

            summary = sync_to_supabase()
            if not summary.get("skipped"):
                log.info("mcp sync: %s", summary.get("counts"))
        except Exception:  # noqa: BLE001 — o SQLite já commitou; só registra
            log.exception("mcp sync falhou após escrita")
        finally:
            _sync_lock.release()

    threading.Thread(target=run, name="mcp-sync", daemon=True).start()


def _check_len(field: str, value: str | None, max_len: int) -> None:
    if value is not None and len(value) > max_len:
        fail("invalid_argument", f"{field} passa de {max_len} caracteres")


def register_product(name: str) -> ProductOut:
    name = " ".join((name or "").split())
    if not name:
        fail("invalid_argument", "name é obrigatório")
    _check_len("name", name, 200)
    with db.connect() as session:
        db.init(session)
        who = actor()
        p, created = db.get_or_create_product(session, name, actor=who)
        if created:
            db.audit(session, actor=who, action="create", entity="product", entity_id=p.id,
                     changes={"name": p.name})
        out: ProductOut = {"id": p.id, "name": p.name, "created": created}
    if created:
        _sync_in_background()
    return out


def register_variation(product_id: int, name: str, url: str, title: str | None = None,
                       gtin: str | None = None, target_price: float | None = None,
                       enabled: bool = True) -> VariationWriteOut:
    name = " ".join((name or "").split())
    url = (url or "").strip()
    if not name or not url:
        fail("invalid_argument", "name e url são obrigatórios")
    _check_len("name", name, 200)
    _check_len("url", url, 2048)
    _check_len("title", title, 300)
    if target_price is not None and target_price <= 0:
        fail("invalid_argument", "target_price deve ser maior que zero")
    if gtin and clean_gtin(gtin) is None:
        fail("invalid_argument", f"GTIN inválido: {gtin}", hint="confira o dígito verificador ou omita")
    try:
        assert_public_http_url(url)
    except ValueError as e:
        fail("invalid_argument", f"url recusada: {e}", hint="use um link http(s) público da loja")

    with db.connect() as session:
        db.init(session)
        product = session.get(Product, product_id)
        if product is None:
            fail("not_found", f"produto {product_id} não existe", hint="use register_product antes")
        who = actor()
        try:
            v, created = db.upsert_variation(
                session, product_id, name=name, url=url,
                title=title or f"{product.name} {name}", gtin=gtin,
                target_price=target_price, enabled=enabled, actor=who,
            )
        except ValueError as e:
            fail("duplicate", str(e))
        if created:
            db.audit(session, actor=who, action="create", entity="variation", entity_id=v.id,
                     changes={"product_id": product_id, "name": v.name, "url": v.url,
                              "gtin": v.gtin, "target_price_cents": v.target_price_cents,
                              "enabled": v.enabled})
        out = {**db.variation_to_dict(v), "created": created}
    if created:
        _sync_in_background()
    return out  # type: ignore[return-value]


def update_variation(variation_id: int, target_price: float | None = None,
                     clear_target_price: bool = False, enabled: bool | None = None,
                     archived: bool | None = None) -> VariationWriteOut:
    if target_price is not None and target_price <= 0:
        fail("invalid_argument", "target_price deve ser maior que zero",
             hint="para remover o alvo use clear_target_price=true")
    with db.connect() as session:
        db.init(session)
        who = actor()
        fields = ("target_price_cents", "enabled", "archived_at")
        before_v = session.get(db.Variation, variation_id)
        before = {f: getattr(before_v, f) for f in fields} if before_v else {}
        try:
            v = db.update_variation(session, variation_id, actor=who, target_price=target_price,
                                    clear_target=clear_target_price, enabled=enabled, archived=archived)
        except LookupError as e:
            fail("not_found", str(e))
        diff = {f: [before[f], getattr(v, f)] for f in fields if before[f] != getattr(v, f)}
        if diff:
            db.audit(session, actor=who, action="archive" if archived else "update",
                     entity="variation", entity_id=v.id, changes=diff)
        out = {**db.variation_to_dict(v), "created": False}
    _sync_in_background()
    return out  # type: ignore[return-value]


def search_catalog(q: str | None = None, gtin: str | None = None, url: str | None = None,
                   store: str | None = None, include_archived: bool = False,
                   limit: int = 50, cursor: str | None = None) -> VariationPage:
    limit = clamp_limit(limit)
    after = parse_cursor(cursor)
    with db.connect() as session:
        db.init(session)
        stmt = (select(Variation).join(Product).options(selectinload(Variation.product))
                .order_by(Variation.id).limit(limit + 1))
        if after is not None:
            stmt = stmt.where(Variation.id > after)
        if not include_archived:
            stmt = stmt.where(Variation.archived_at.is_(None))
        if gtin:
            stmt = stmt.where(Variation.gtin == (clean_gtin(gtin) or gtin))
        if url:
            stmt = stmt.where(Variation.url == url.strip())
        if store:
            stmt = stmt.where(Variation.store == store.lower().removeprefix("www."))
        if q:
            like = f"%{q.strip()}%"
            stmt = stmt.where(Product.name.ilike(like) | Variation.name.ilike(like)
                              | Variation.title.ilike(like))
        rows = session.scalars(stmt).all()
        items = [db.variation_to_dict(v) for v in rows[:limit]]
        nxt = str(rows[limit - 1].id) if len(rows) > limit else None
    return {"items": items, "next_cursor": nxt}  # type: ignore[typeddict-item]


def list_catalog(product_id: int | None = None, limit: int = 50,
                 cursor: str | None = None) -> CatalogPage:
    limit = clamp_limit(limit)
    after = parse_cursor(cursor)
    with db.connect() as session:
        db.init(session)
        stmt = (select(Product).options(selectinload(Product.variations))
                .where(Product.archived_at.is_(None)).order_by(Product.id).limit(limit + 1))
        if product_id is not None:
            stmt = stmt.where(Product.id == product_id)
        if after is not None:
            stmt = stmt.where(Product.id > after)
        rows = session.scalars(stmt).all()
        items = [{
            "id": p.id, "name": p.name,
            "variations": [{
                "id": v.id, "name": v.name, "store": v.store, "url": v.url,
                "last_price": None if v.last_price_cents is None else v.last_price_cents / 100,
                "target_price": None if v.target_price_cents is None else v.target_price_cents / 100,
                "last_status": v.last_status, "enabled": v.enabled,
            } for v in p.variations if v.archived_at is None],
        } for p in rows[:limit]]
        nxt = str(rows[limit - 1].id) if len(rows) > limit else None
    return {"items": items, "next_cursor": nxt}  # type: ignore[typeddict-item]


BULK_MAX = 50


def bulk_register_variations(items: list[BulkItem]) -> BulkOut:
    """Cadastra até 50 variações; cada item tem seu resultado e um erro não derruba os outros.

    Cadastrar é barato; a verificação (abrir a página e ler o preço) vai para a fila:
    variação nova entra na frente e é checada no próximo lote (≤ 5 min).
    """
    if not items:
        fail("invalid_argument", "items vazio")
    if len(items) > BULK_MAX:
        fail("invalid_argument", f"no máximo {BULK_MAX} itens por chamada",
             hint=f"divida em lotes de {BULK_MAX}")
    results, created, existing = [], 0, 0
    for i, it in enumerate(items):
        try:
            p = register_product(str(it.get("product") or ""))
            v = register_variation(p["id"], str(it.get("name") or ""), str(it.get("url") or ""),
                                   it.get("title"), it.get("gtin"), it.get("target_price"))
        except ToolError as e:
            try:
                err = json.loads(str(e))
            except ValueError:
                err = {"code": "invalid_argument", "message": str(e)}
            results.append({"index": i, "ok": False,
                            "error": {"code": err.get("code", "invalid_argument"),
                                      "message": err.get("message", str(e))}})
            continue
        created += v["created"]
        existing += not v["created"]
        results.append({"index": i, "ok": True, "product_id": p["id"],
                        "variation_id": v["id"], "created": v["created"]})
    failed = len(items) - created - existing
    return {"results": results, "created": created, "existing": existing, "failed": failed,
            "queued_for_check": created}


def get_queue_status() -> QueueOut:
    with db.connect() as session:
        db.init(session)
        return db.queue_status(session)  # type: ignore[return-value]
