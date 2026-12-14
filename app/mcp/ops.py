"""Operações MCP além do cadastro: deals, histórico com análise, ciclo e Telegram."""
from __future__ import annotations

from sqlalchemy import select

from app import config, database as db, notifications as notifier
from app.core.pricing import assess_price
from app.database.models import Deal, Variation
from app.database.session import ago
from app.mcp.contract import clamp_limit, fail, parse_cursor
from app.mcp.schemas import DealPage, HuntOut, PriceHistoryOut, TelegramOut


def list_deals(only_sent: bool = True, since_hours: int | None = None, include_quotes: bool = False,
               limit: int = 50, cursor: str | None = None) -> DealPage:
    limit = clamp_limit(limit)
    before = parse_cursor(cursor)
    with db.connect() as session:
        db.init(session)
        q = select(Deal).options(*db.DEAL_LOAD).order_by(Deal.id.desc()).limit(limit + 1)
        if only_sent:
            q = q.where(Deal.alert_status == "sent")
        if since_hours is not None:
            q = q.where(Deal.created_at >= ago(hours=since_hours))
        if before is not None:
            q = q.where(Deal.id < before)
        rows = session.scalars(q).all()
        items = [db.deal_to_dict(d, include_quotes=include_quotes) for d in rows[:limit]]
        nxt = str(rows[limit - 1].id) if len(rows) > limit else None
    return {"items": items, "next_cursor": nxt}  # type: ignore[typeddict-item]


def get_price_history(variation_id: int, days: int = 90, limit: int = 200) -> PriceHistoryOut:
    """Histórico (mais novo primeiro) + leitura: o preço atual é baixo de verdade ou só promoção?"""
    if not 1 <= days <= 3650:
        fail("invalid_argument", "days deve estar entre 1 e 3650")
    with db.connect() as session:
        db.init(session)
        v = session.get(Variation, variation_id)
        if v is None:
            fail("not_found", f"variação {variation_id} não existe",
                 hint="use search_catalog para achar o id")
        page = db.history_page(session, variation_id, days=days, limit=clamp_limit(limit))
        prices = db.history_prices(session, variation_id, days)  # antigo → novo
        current = prices[-1] if prices else None
        a = assess_price(
            current, prices[:-1], drop_pct=config.DROP_PCT, min_points=config.MIN_HISTORY_POINTS,
            target_price=v.target_price_cents / 100 if v.target_price_cents else None,
            market_prices=db.sibling_prices(session, v, config.MARKET_FRESH_DAYS),
        ) if current is not None else None
        verdict = ("insufficient_history" if a is None or (a.normal_price is None and not a.hit)
                   else a.reason_code or ("fake_promo" if a.fake_promo else "normal"))
        return {
            "variation": db.variation_to_dict(v),
            "analysis": {
                "current_price": current,
                "verdict": verdict,
                "reason": a.reason if a else "sem coletas na janela",
                "normal_price": a.normal_price if a else None,
                "min_price": a.min_price if a else None,
                "market_price": a.market_price if a else None,
                "points_in_window": len(prices),
            },
            **page,
        }


def run_hunt_once(*, confirm: bool = False) -> HuntOut:
    """Dispara um ciclo. Guard: MCP_ALLOW_HUNT + confirm=true."""
    if not config.MCP_ALLOW_HUNT:
        fail("forbidden", "run_hunt_once desabilitado no servidor",
             hint="o dono precisa definir MCP_ALLOW_HUNT=1")
    if not confirm:
        fail("confirm_required", "ação custosa: abre o navegador em todas as variações",
             hint="chame de novo com confirm=true")
    from app.mcp.contract import actor
    from app.scraping import CycleBusy, run_cycle_isolated

    with db.connect() as session:
        db.init(session)
        db.audit(session, actor=actor(), action="run_cycle", entity="cycle")
    try:
        summary = run_cycle_isolated()
    except CycleBusy:
        fail("busy", "já existe um ciclo rodando", hint="tente de novo em alguns minutos")
    return {"ok": True, "summary": summary}


def test_telegram() -> TelegramOut:
    ok = notifier.send("✅ MCP test_telegram (ofertas)")
    return {"ok": ok, "via_worker": bool(config.TELEGRAM_WORKER_URL)}
