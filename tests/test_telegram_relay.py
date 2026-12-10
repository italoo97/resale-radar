"""Relay runner → Worker (HMAC + payload)."""
from __future__ import annotations

import json

import httpx

from app import config
from app.notifications.relay import send_via_worker
from app.security.hmac_webhook import verify


def test_send_via_worker_posts_signed_payload(monkeypatch):
    captured = {}

    def fake_post(url, content=None, headers=None, timeout=None):
        captured["url"] = url
        captured["body"] = content.decode()
        captured["headers"] = headers
        req = httpx.Request("POST", url)
        return httpx.Response(200, json={"ok": True, "sent": True}, request=req)

    monkeypatch.setattr(config, "TELEGRAM_WORKER_URL", "https://worker.example/internal/telegram/alert")
    monkeypatch.setattr(config, "RUNNER_WEBHOOK_SECRET", "s3cret")
    monkeypatch.setattr(httpx, "post", fake_post)

    assert send_via_worker("hi", listing_id=7, buy_price=99.5) is True
    body = captured["body"]
    payload = json.loads(body)
    assert payload == {"text": "hi", "listing_id": 7, "buy_price": 99.5}
    assert verify(
        "s3cret",
        captured["headers"]["x-ofertas-timestamp"],
        body,
        captured["headers"]["x-ofertas-signature"],
    )


def test_send_via_worker_respects_dedupe_skip(monkeypatch):
    def fake_post(url, content=None, headers=None, timeout=None):
        req = httpx.Request("POST", url)
        return httpx.Response(
            200, json={"ok": True, "sent": False, "skipped": True, "reason": "realert_dedupe"}, request=req,
        )

    monkeypatch.setattr(config, "TELEGRAM_WORKER_URL", "https://worker.example/internal/telegram/alert")
    monkeypatch.setattr(config, "RUNNER_WEBHOOK_SECRET", "s3cret")
    monkeypatch.setattr(httpx, "post", fake_post)
    assert send_via_worker("hi", listing_id=1, buy_price=10) is False
