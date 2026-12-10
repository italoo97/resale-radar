"""Alertas pelo Telegram. Preferência: Worker Cloudflare; fallback direto."""
from __future__ import annotations

import logging
from html import escape

import httpx

from app import config
from app.notifications.relay import send_via_worker

log = logging.getLogger(__name__)


def send(text: str, *, listing_id: int | None = None, buy_price: float | None = None) -> bool:
    """Envia alerta. Com TELEGRAM_WORKER_URL, o Worker faz send + dedupe REALERT_HOURS."""
    if config.TELEGRAM_WORKER_URL and listing_id is not None and buy_price is not None:
        return send_via_worker(text, listing_id=listing_id, buy_price=buy_price)
    return _send_direct(text)


def _send_direct(text: str) -> bool:
    if not (config.TELEGRAM_TOKEN and config.TELEGRAM_CHAT_ID):
        log.info("[telegram desativado] %s", text)
        return False
    try:
        r = httpx.post(
            f"https://api.telegram.org/bot{config.TELEGRAM_TOKEN}/sendMessage",
            json={"chat_id": config.TELEGRAM_CHAT_ID, "text": text,
                  "parse_mode": "HTML", "disable_web_page_preview": False},
            timeout=15,
        )
        r.raise_for_status()
        return True
    except httpx.HTTPError as e:
        # Nunca logar str(e): a URL do httpx inclui /bot<TOKEN>/
        status = getattr(getattr(e, "response", None), "status_code", None)
        log.error("falha ao enviar Telegram: %s status=%s", type(e).__name__, status)
        return False


def _context_lines(a) -> list[str]:
    """Contexto que diz se o preço é baixo de verdade: normal, mínima e mercado."""
    parts = []
    if a.normal_price is not None:
        parts.append(f"normal R$ {a.normal_price:.2f}")
    if a.min_price is not None:
        parts.append(f"mínima R$ {a.min_price:.2f}")
    if a.market_price is not None:
        parts.append(f"outras lojas R$ {a.market_price:.2f}")
    return [f"📊 {' · '.join(parts)}"] if parts else []


def _headline(product, buy_price: float, a) -> list[str]:
    name = f"{product['product_name']} — {product['name']}" if product["name"] != "default" else product["title"]
    return [
        f"<b>{escape(name[:120])}</b>",
        f"R$ <b>{buy_price:.2f}</b> em {escape(product['store'])} ({escape(a.reason)})",
        *_context_lines(a),
    ]


def format_drop(product, buy_price: float, a) -> str:
    lines = _headline(product, buy_price, a)
    lines[0] = "📉 " + lines[0]
    lines.append(escape(product["url"]))
    return "\n".join(lines)


def format_deal(product, buy_price: float, a, best, others: list) -> str:
    lines = _headline(product, buy_price, a)
    lines[0] = "🔥 " + lines[0]
    lines += [
        f"Melhor revenda: <b>{escape(best.channel)}</b> ~R$ {best.market_price:.2f} "
        f"→ líquido R$ {best.net:.2f}",
        f"Lucro estimado: <b>R$ {best.profit:.2f}</b> ({best.margin * 100:.0f}%)",
    ]
    for o in others:
        lines.append(f"• {escape(o.channel)}: R$ {o.market_price:.2f} (lucro R$ {o.profit:.2f}, {o.samples} anúncios)")
    lines.append(escape(product["url"]))
    return "\n".join(lines)
