"""Consultas e escritas do catálogo (produto → variação → histórico) e dos deals.

Dinheiro entra e sai daqui em **reais** (float); no banco fica em centavos.
"""
from __future__ import annotations

import json
from urllib.parse import urlparse

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app import config
from app.core.matching import clean_gtin, normalize
from app.core.pricing import ChannelResult, PriceAssessment, to_brl, to_cents
from app.database.models import AuditLog, Deal, Kv, MarketQuote, PriceHistory, Product, Variation
from app.database.session import ago, ahead, now


def store_from_url(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    return host.removeprefix("www.")


# ---------- produtos ----------

def get_or_create_product(session: Session, name: str, *, actor: str = "system") -> tuple[Product, bool]:
    name = " ".join((name or "").split())
    norm = normalize(name)
    if not norm:
        raise ValueError("nome do produto vazio")
    existing = session.scalar(select(Product).where(Product.name_norm == norm))
    if existing:
        return existing, False
    ts = now()
    obj = Product(name=name, name_norm=norm, created_by=actor, updated_by=actor,
                  created_at=ts, updated_at=ts)
    session.add(obj)
    session.flush()
    return obj, True


# ---------- variações ----------

def get_variation_by_url(session: Session, url: str) -> Variation | None:
    return session.scalar(select(Variation).where(Variation.url == url))


def upsert_variation(
    session: Session, product_id: int, *, name: str, url: str, title: str,
    gtin: str | None = None, image_url: str | None = None,
    target_price: float | None = None, enabled: bool = True, actor: str = "system",
) -> tuple[Variation, bool]:
    """Cria a variação, ou devolve a existente com a mesma URL (`created=False`).

    A URL é a identidade: a mesma URL nunca vira duas variações.
    """
    existing = get_variation_by_url(session, url)
    if existing:
        if existing.product_id != product_id:
            raise ValueError(
                f"url já cadastrada na variação {existing.id} do produto {existing.product_id}"
            )
        return existing, False
    ts = now()
    obj = Variation(
        product_id=product_id, name=" ".join((name or "default").split()), gtin=clean_gtin(gtin),
        store=store_from_url(url), url=url, title=title, image_url=image_url,
        target_price_cents=to_cents(target_price), enabled=enabled,
        created_by=actor, updated_by=actor, created_at=ts, updated_at=ts,
    )
    session.add(obj)
    session.flush()
    return obj, True


def update_variation(session: Session, variation_id: int, *, actor: str = "system",
                     target_price: float | None = None, clear_target: bool = False,
                     enabled: bool | None = None, archived: bool | None = None) -> Variation:
    v = session.get(Variation, variation_id)
    if v is None:
        raise LookupError(f"variação {variation_id} não existe")
    if clear_target:
        v.target_price_cents = None
    elif target_price is not None:
        v.target_price_cents = to_cents(target_price)
    if enabled is not None:
        v.enabled = enabled
        if enabled:
            v.consecutive_failures = 0
    if archived is not None:
        v.archived_at = now() if archived else None
    v.updated_by = actor
    v.updated_at = now()
    session.flush()
    return v


def _active():
    return (Variation.enabled.is_(True), Variation.archived_at.is_(None))


def due_variations(session: Session, limit: int) -> list[Variation]:
    """Fila de verificação: nunca verificadas primeiro, depois as mais atrasadas."""
    return list(session.scalars(
        select(Variation)
        .where(*_active(), or_(Variation.next_check_at.is_(None), Variation.next_check_at <= now()))
        .order_by(Variation.next_check_at.is_not(None), Variation.next_check_at, Variation.id)
        .limit(limit)
    ).all())


def lease(session: Session, variation_ids: list[int], minutes: int) -> None:
    """Reserva o lote: se o processo morrer no meio, essas voltam só depois de `minutes`
    e o próximo lote pega outras (a fila nunca fica presa nas mesmas)."""
    if variation_ids:
        until = ahead(minutes=minutes)
        for v in session.scalars(select(Variation).where(Variation.id.in_(variation_ids))):
            v.next_check_at = until
        session.flush()


def _schedule(v: Variation, *, failed: bool) -> None:
    """Próxima verificação. Erro seguido espera mais (2x, 4x, 8x, 16x; no máximo 24 h)."""
    minutes = config.CHECK_INTERVAL_MIN
    if failed:
        minutes = min(minutes * 2 ** min(v.consecutive_failures, 4), 24 * 60)
    v.next_check_at = ahead(minutes=minutes)


def queue_status(session: Session) -> dict:
    ts = now()
    base = select(func.count()).select_from(Variation).where(*_active())
    count = lambda *w: int(session.scalar(base.where(*w)) or 0)  # noqa: E731
    due = count(or_(Variation.next_check_at.is_(None), Variation.next_check_at <= ts))
    per_hour = config.CHECK_BATCH_SIZE * 12  # lote a cada 5 min
    return {
        "active": count(),
        "never_checked": count(Variation.last_status == "never"),
        "due_now": due,
        "failing": count(Variation.last_status == "error"),
        "out_of_stock": count(Variation.last_status == "out_of_stock"),
        "disabled_by_failures": int(session.scalar(
            select(func.count()).select_from(Variation).where(
                Variation.enabled.is_(False), Variation.archived_at.is_(None),
                Variation.consecutive_failures >= config.MAX_FAILURES)) or 0),
        "oldest_due_at": session.scalar(
            select(func.min(Variation.next_check_at)).where(*_active(), Variation.next_check_at <= ts)),
        "last_seen_at": session.scalar(select(func.max(Variation.last_seen_at))),
        "checks_per_hour": per_hour,
        "minutes_to_drain": round(due / per_hour * 60) if due else 0,
    }


def record_observation(session: Session, variation_id: int, price: float, *,
                       title: str | None = None, image_url: str | None = None,
                       gtin: str | None = None) -> Variation:
    """Coleta bem-sucedida: atualiza o último preço e zera as falhas."""
    v = session.get(Variation, variation_id)
    if v is None:
        raise LookupError(f"variação {variation_id} não existe")
    ts = now()
    v.last_price_cents = to_cents(price)
    v.last_seen_at = ts
    v.last_status = "ok"
    v.consecutive_failures = 0
    _schedule(v, failed=False)
    v.updated_at = ts
    if title:
        v.title = title[:300]
    if image_url:
        v.image_url = image_url
    if v.gtin is None:
        v.gtin = clean_gtin(gtin)  # só preenche se vier um GTIN válido
    session.flush()
    return v


def record_failure(session: Session, variation_id: int, status: str) -> Variation:
    """Coleta falhou (`out_of_stock` | `error`). No limite, desativa e avisa no log."""
    v = session.get(Variation, variation_id)
    if v is None:
        raise LookupError(f"variação {variation_id} não existe")
    v.last_status = status
    v.consecutive_failures += 1
    v.updated_at = now()
    _schedule(v, failed=status == "error")
    if status == "error" and v.consecutive_failures >= config.MAX_FAILURES:
        v.enabled = False
        v.updated_by = "cycle"
    session.flush()
    return v


def upsert_scraped(session: Session, url: str, title: str, *, gtin: str | None = None,
                   image_url: str | None = None, target_price: float | None = None) -> Variation:
    """Legado/testes: item raspado sem variação cadastrada → produto + variação "default"."""
    v = get_variation_by_url(session, url)
    if v:
        return v
    product, _ = get_or_create_product(session, title, actor="cycle")
    v, _ = upsert_variation(session, product.id, name="default", url=url, title=title,
                            gtin=gtin, image_url=image_url, target_price=target_price,
                            actor="cycle")
    return v


def sibling_prices(session: Session, v: Variation, fresh_days: int) -> list[float]:
    """Último preço da **mesma variação em outras lojas** (valor de mercado).

    Mesma variação = mesmo GTIN; sem GTIN, mesmo nome de variação no mesmo produto.
    """
    rows = session.scalars(
        select(Variation).where(
            Variation.product_id == v.product_id,
            Variation.id != v.id,
            Variation.archived_at.is_(None),
            Variation.last_price_cents.is_not(None),
            Variation.last_seen_at >= ago(days=fresh_days),
        )
    ).all()
    key = normalize(v.name)
    same = [r for r in rows if (r.gtin == v.gtin if v.gtin else normalize(r.name) == key)]
    return [to_brl(r.last_price_cents) for r in same]


def variation_context(session: Session, variation_id: int) -> dict | None:
    """Variação + produto como dict (Motor 2 / Telegram)."""
    v = session.get(Variation, variation_id)
    if v is None:
        return None
    return {
        "id": v.id, "product_id": v.product_id, "product_name": v.product.name,
        "name": v.name, "gtin": v.gtin, "store": v.store, "url": v.url, "title": v.title,
        "image_url": v.image_url, "target_price": to_brl(v.target_price_cents),
        "last_price": to_brl(v.last_price_cents),
    }


def variation_to_dict(v: Variation) -> dict:
    return {
        "id": v.id, "product_id": v.product_id, "product_name": v.product.name,
        "name": v.name, "gtin": v.gtin, "store": v.store, "url": v.url, "title": v.title,
        "image_url": v.image_url, "target_price": to_brl(v.target_price_cents),
        "last_price": to_brl(v.last_price_cents), "last_seen_at": v.last_seen_at,
        "last_status": v.last_status, "consecutive_failures": v.consecutive_failures,
        "enabled": v.enabled, "archived": v.archived_at is not None,
        "created_at": v.created_at, "updated_at": v.updated_at,
    }


# ---------- histórico ----------

def history_prices(session: Session, variation_id: int, days: int) -> list[float]:
    """Preços da janela, do mais antigo para o mais novo (entrada do Motor 1)."""
    rows = session.scalars(
        select(PriceHistory.price_cents)
        .where(PriceHistory.variation_id == variation_id, PriceHistory.seen_at >= ago(days=days))
        .order_by(PriceHistory.seen_at)
    ).all()
    return [c / 100 for c in rows]


def add_price(session: Session, variation_id: int, price: float, *, in_stock: bool = True) -> None:
    session.add(PriceHistory(variation_id=variation_id, price_cents=to_cents(price),
                             in_stock=in_stock, seen_at=now()))
    session.flush()


def history_page(session: Session, variation_id: int, *, days: int, limit: int) -> dict:
    """Histórico paginado do **mais novo** para o mais antigo (nunca corta os recentes)."""
    limit = max(1, min(int(limit), 1000))
    rows = session.scalars(
        select(PriceHistory)
        .where(PriceHistory.variation_id == variation_id, PriceHistory.seen_at >= ago(days=days))
        .order_by(PriceHistory.seen_at.desc(), PriceHistory.id.desc())
        .limit(limit + 1)
    ).all()
    items = [{"price": to_brl(r.price_cents), "in_stock": r.in_stock, "seen_at": r.seen_at}
             for r in rows[:limit]]
    return {"items": items, "count": len(items), "truncated": len(rows) > limit}


# ---------- deals ----------

def recent_alerted_deal(session: Session, variation_id: int, hours: int) -> Deal | None:
    return session.scalar(
        select(Deal)
        .where(Deal.variation_id == variation_id, Deal.alert_status == "sent",
               Deal.created_at >= ago(hours=hours))
        .order_by(Deal.created_at.desc())
        .limit(1)
    )


def insert_deal(session: Session, variation_id: int, buy_price: float, assessment: PriceAssessment,
                quotes: list[ChannelResult], *, alert: bool) -> int:
    deal = Deal(
        variation_id=variation_id, buy_price_cents=to_cents(buy_price),
        reason_code=assessment.reason_code, reason=assessment.reason[:300],
        normal_price_cents=to_cents(assessment.normal_price),
        min_price_cents=to_cents(assessment.min_price),
        market_price_cents=to_cents(assessment.market_price),
        alert_status="pending" if alert else "skipped", created_at=now(),
    )
    session.add(deal)
    session.flush()
    for q in quotes:
        session.add(MarketQuote(
            deal_id=deal.id, channel=q.channel, median_price_cents=to_cents(q.market_price),
            net_cents=to_cents(q.net), profit_cents=to_cents(q.profit),
            margin_bp=int(round(q.margin * 10000)), samples=q.samples,
        ))
    session.flush()
    return deal.id


def set_alert_status(session: Session, deal_id: int, status: str) -> None:
    deal = session.get(Deal, deal_id)
    if deal is not None:
        deal.alert_status = status
        if status == "sent":
            deal.alerted_at = now()
        session.flush()


def deal_to_dict(d: Deal, *, include_quotes: bool = True) -> dict:
    """Deal com variação/produto/quotes já carregados (selectinload)."""
    v = d.variation
    best = d.quotes[0] if d.quotes else None
    out = {
        "id": d.id, "variation_id": d.variation_id, "product_id": v.product_id,
        "product_name": v.product.name, "variation_name": v.name,
        "title": v.title, "url": v.url, "store": v.store, "image_url": v.image_url,
        "buy_price": to_brl(d.buy_price_cents), "reason_code": d.reason_code, "reason": d.reason,
        "normal_price": to_brl(d.normal_price_cents), "min_price": to_brl(d.min_price_cents),
        "market_price": to_brl(d.market_price_cents),
        "best_channel": best.channel if best else None,
        "resale_price": to_brl(best.median_price_cents) if best else None,
        "profit": to_brl(best.profit_cents) if best else None,
        "margin": best.margin_bp / 10000 if best else None,
        "alert_status": d.alert_status, "alerted_at": d.alerted_at, "created_at": d.created_at,
    }
    if include_quotes:
        out["quotes"] = [{
            "channel": q.channel, "median_price": to_brl(q.median_price_cents),
            "net": to_brl(q.net_cents), "profit": to_brl(q.profit_cents),
            "margin": q.margin_bp / 10000, "samples": q.samples, "best_url": q.best_url,
        } for q in d.quotes]
    return out


DEAL_LOAD = (selectinload(Deal.variation).selectinload(Variation.product), selectinload(Deal.quotes))


# ---------- auditoria ----------

def audit(session: Session, *, actor: str, action: str, entity: str,
          entity_id: int | str | None = None, changes: dict | None = None) -> None:
    """Registra uma escrita na mesma transação dela.

    `changes` deve ser montado campo a campo pelo chamador (allowlist): nunca passar
    objetos inteiros, tokens ou senhas.
    """
    session.add(AuditLog(
        at=now(), actor=actor[:200], action=action[:40], entity=entity[:40],
        entity_id=None if entity_id is None else str(entity_id)[:80],
        changes=json.dumps(changes, ensure_ascii=False, default=str) if changes else None,
    ))
    session.flush()


# ---------- kv / utilitários ----------

def kv_get(session: Session, key: str) -> str | None:
    row = session.get(Kv, key)
    return row.value if row else None


def kv_set(session: Session, key: str, value: str) -> None:
    row = session.get(Kv, key)
    if row:
        row.value = value
    else:
        session.add(Kv(key=key, value=value))
    session.flush()


def count_table(session: Session, model) -> int:
    return int(session.scalar(select(func.count()).select_from(model)) or 0)
