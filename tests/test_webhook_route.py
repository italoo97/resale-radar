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
        "app.api.routes.webhook.run_cycle_isolated",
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
        "app.api.routes.webhook.run_cycle_isolated",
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


def test_isolated_cycle_returns_child_json(monkeypatch):
    import sys

    from app.scraping import cycle

    monkeypatch.setattr(cycle, "_cycle_cmd", lambda: [sys.executable, "-c",
                        "print('log qualquer'); print('{\"scraped\": 3}')"])
    assert cycle.run_cycle_isolated(timeout_s=20) == {"scraped": 3}
    assert not cycle.CYCLE_LOCK.locked()


def test_isolated_cycle_kills_whole_process_group_on_timeout(monkeypatch, tmp_path):
    """Travou → filho e netos (o "Chromium") morrem e o lock é liberado."""
    import os
    import sys
    import time

    from app.scraping import cycle

    pidfile = tmp_path / "grandchild.pid"
    script = (
        "import subprocess, sys, time\n"
        f"p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
        f"open({str(pidfile)!r}, 'w').write(str(p.pid))\n"
        "time.sleep(60)\n"
    )
    monkeypatch.setattr(cycle, "_cycle_cmd", lambda: [sys.executable, "-c", script])
    out = cycle.run_cycle_isolated(timeout_s=2)
    assert out == {"ok": False, "error": "timeout", "timeout_s": 2}
    assert not cycle.CYCLE_LOCK.locked()
    grandchild = int(pidfile.read_text())
    time.sleep(0.3)
    try:
        os.kill(grandchild, 0)
        alive = True
    except ProcessLookupError:
        alive = False
    assert not alive
