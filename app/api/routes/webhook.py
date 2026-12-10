"""Webhook assinado: Cloudflare DO → dispara um ciclo no runner."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Header, HTTPException, Request

from app import config
from app.scraping import engines
from app.security.hmac_webhook import verify

log = logging.getLogger(__name__)
router = APIRouter()


@router.post("/internal/run-cycle")
async def run_cycle_webhook(
    request: Request,
    x_ofertas_timestamp: str | None = Header(default=None),
    x_ofertas_signature: str | None = Header(default=None),
):
    secret = (config.RUNNER_WEBHOOK_SECRET or "").strip()
    if not secret:
        raise HTTPException(503, "RUNNER_WEBHOOK_SECRET não configurado")

    body = (await request.body()).decode("utf-8")
    if not verify(secret, x_ofertas_timestamp or "", body, x_ofertas_signature or ""):
        raise HTTPException(401, "assinatura inválida")

    log.info("webhook: disparando hunt-once")
    summary = engines.run_cycle()
    return {"ok": True, "summary": summary}
