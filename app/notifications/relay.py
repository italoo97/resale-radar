"""Relay de alerta para o Worker Cloudflare (Telegram + dedupe lá)."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

import httpx

from app import config
from app.security.hmac_webhook import sign

log = logging.getLogger(__name__)


def send_via_worker(text: str, *, listing_id: int, buy_price: float) -> bool:
    url = (config.TELEGRAM_WORKER_URL or "").strip()
    secret = (config.RUNNER_WEBHOOK_SECRET or "").strip()
    if not url or not secret:
        log.warning("TELEGRAM_WORKER_URL/RUNNER_WEBHOOK_SECRET ausentes")
        return False

    body = __import__("json").dumps(
        {"text": text, "listing_id": listing_id, "buy_price": buy_price},
        ensure_ascii=False,
    )
    ts = datetime.now(timezone.utc).isoformat()
    sig = f"sha256={sign(secret, ts, body)}"
    try:
        r = httpx.post(
            url,
            content=body.encode("utf-8"),
            headers={
                "content-type": "application/json",
                "x-ofertas-timestamp": ts,
                "x-ofertas-signature": sig,
            },
            timeout=20,
        )
        r.raise_for_status()
        data = r.json()
        if data.get("skipped"):
            log.info("telegram worker dedupe: %s", data.get("reason"))
            return False
        return bool(data.get("sent") or data.get("ok"))
    except (httpx.HTTPError, ValueError) as e:
        status = getattr(getattr(e, "response", None), "status_code", None)
        log.error("falha relay telegram worker: %s status=%s", type(e).__name__, status)
        return False
