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


def format_drop(product, buy_price: float, reason: str) -> str:
    return (f"📉 <b>{escape(product['title'][:120])}</b>\n"
            f"R$ {buy_price:.2f} em {escape(product['site'])} ({escape(reason)})\n{escape(product['url'])}")


def format_deal(product, buy_price: float, reason: str, best, others: list) -> str:
    lines = [
        f"🔥 <b>{escape(product['title'][:120])}</b>",
        f"Compra: <b>R$ {buy_price:.2f}</b> em {escape(product['site'])} ({escape(reason)})",
        f"Melhor revenda: <b>{escape(best.channel)}</b> ~R$ {best.market_price:.2f} "
        f"→ líquido R$ {best.net:.2f}",
        f"Lucro estimado: <b>R$ {best.profit:.2f}</b> ({best.margin * 100:.0f}%)",
    ]
    for o in others:
        lines.append(f"• {escape(o.channel)}: R$ {o.market_price:.2f} (lucro R$ {o.profit:.2f}, {o.samples} anúncios)")
    lines.append(escape(product["url"]))
    return "\n".join(lines)
