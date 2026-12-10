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
        "app.api.routes.webhook.run_cycle",
        lambda: called.append(1) or {"ok": True},
    )
    assert not webhook_mod.CYCLE_LOCK.locked()

    body = '{"action":"hunt-once"}'
    client = TestClient(app)
    r = client.post("/internal/run-cycle", content=body, headers=_signed_headers(secret, body))
    assert r.status_code == 202
    assert r.json() == {"ok": True, "accepted": True}
    assert called == [1]
    assert not webhook_mod.CYCLE_LOCK.locked()


def test_run_cycle_webhook_409_when_busy(monkeypatch):
    secret = "test-webhook-secret"
    monkeypatch.setattr("app.api.routes.webhook.config.RUNNER_WEBHOOK_SECRET", secret)
    called: list[int] = []
    monkeypatch.setattr(
        "app.api.routes.webhook.run_cycle",
        lambda: called.append(1),
    )
    assert webhook_mod.CYCLE_LOCK.acquire(blocking=False)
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
        webhook_mod.CYCLE_LOCK.release()


def test_run_cycle_raises_busy_for_any_caller():
    """O lock vive em run_cycle: MCP e CLI também são barrados."""
    import pytest

    from app.scraping import CycleBusy, run_cycle
    from app.scraping.cycle import CYCLE_LOCK

    assert CYCLE_LOCK.acquire(blocking=False)
    try:
        with pytest.raises(CycleBusy):
            run_cycle(items=[])
    finally:
        CYCLE_LOCK.release()
