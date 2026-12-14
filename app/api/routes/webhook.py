"""Webhook assinado: Cloudflare DO → dispara um ciclo no runner."""
from __future__ import annotations

import logging

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Request
from fastapi.responses import JSONResponse

from app import config
from app.scraping import CycleBusy, run_cycle_isolated
from app.scraping.cycle import CYCLE_LOCK
from app.security.hmac_webhook import verify

log = logging.getLogger(__name__)
router = APIRouter()


def _run_cycle_background() -> None:
    try:
        log.info("webhook: ciclo em background (processo isolado)")
        log.info("webhook: ciclo terminou: %s", run_cycle_isolated())
    except CycleBusy:
        log.info("webhook: ciclo já em andamento, disparo ignorado")


@router.post("/internal/run-cycle")
async def run_cycle_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_ofertas_timestamp: str | None = Header(default=None),
    x_ofertas_signature: str | None = Header(default=None),
):
    secret = (config.RUNNER_WEBHOOK_SECRET or "").strip()
    if not secret:
        raise HTTPException(503, "RUNNER_WEBHOOK_SECRET não configurado")

    body = (await request.body()).decode("utf-8")
    if not verify(secret, x_ofertas_timestamp or "", body, x_ofertas_signature or ""):
        raise HTTPException(401, "assinatura inválida")

    # Checagem rápida para responder 409; o lock de verdade é pego dentro de run_cycle.
    if CYCLE_LOCK.locked():
        return JSONResponse(
            {"ok": True, "skipped": True, "reason": "cycle_running"},
            status_code=409,
        )

    background_tasks.add_task(_run_cycle_background)
    return JSONResponse({"ok": True, "accepted": True}, status_code=202)
