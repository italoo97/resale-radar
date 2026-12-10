"""Webhook /internal/run-cycle: 202 em background + 409 se ciclo já roda."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.api.app import app
from app.api.routes import webhook as webhook_mod
from app.security.hmac_webhook import sign


def _signed_headers(secret: str, body: str) -> dict[str, str]:
    ts = datetime.now(timezone.utc).isoformat()
    return {
        "X-Ofertas-Timestamp": ts,
        "X-Ofertas-Signature": f"sha256={sign(secret, ts, body)}",
        "Content-Type": "application/json",
    }


def test_run_cycle_webhook_accepts_202(monkeypatch):
    secret = "test-webhook-secret"
    monkeypatch.setattr("app.api.routes.webhook.config.RUNNER_WEBHOOK_SECRET", secret)
    called: list[int] = []
    monkeypatch.setattr(
        "app.api.routes.webhook.engines.run_cycle",
        lambda: called.append(1) or {"ok": True},
    )
    # ensure lock free
    if webhook_mod._cycle_lock.locked():
        webhook_mod._cycle_lock.release()

    body = '{"action":"hunt-once"}'
    client = TestClient(app)
    r = client.post("/internal/run-cycle", content=body, headers=_signed_headers(secret, body))
    assert r.status_code == 202
    assert r.json() == {"ok": True, "accepted": True}
    assert called == [1]
    assert not webhook_mod._cycle_lock.locked()


def test_run_cycle_webhook_409_when_busy(monkeypatch):
    secret = "test-webhook-secret"
    monkeypatch.setattr("app.api.routes.webhook.config.RUNNER_WEBHOOK_SECRET", secret)
    called: list[int] = []
    monkeypatch.setattr(
        "app.api.routes.webhook.engines.run_cycle",
        lambda: called.append(1),
    )
    assert webhook_mod._cycle_lock.acquire(blocking=False)
    try:
        body = '{"action":"hunt-once"}'
        client = TestClient(app)
        r = client.post(
            "/internal/run-cycle", content=body, headers=_signed_headers(secret, body)
        )
        assert r.status_code == 409
        assert r.json() == {"ok": True, "skipped": True, "reason": "cycle_running"}
        assert called == []
    finally:
        webhook_mod._cycle_lock.release()
