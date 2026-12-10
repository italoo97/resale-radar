"""Token do Telegram não pode vazar em logs de erro httpx."""
from __future__ import annotations

import logging

import httpx

from app import config
from app.notifications import telegram


def test_telegram_direct_401_does_not_log_token(monkeypatch, caplog):
    secret = "SECRET_TELEGRAM_TOKEN_XYZ_never_in_logs"
    monkeypatch.setattr(config, "TELEGRAM_TOKEN", secret)
    monkeypatch.setattr(config, "TELEGRAM_CHAT_ID", "123")
    monkeypatch.setattr(config, "TELEGRAM_WORKER_URL", "")

    def fake_post(url, json=None, timeout=None):
        req = httpx.Request("POST", url)
        resp = httpx.Response(401, request=req, text="Unauthorized")
        raise httpx.HTTPStatusError("401", request=req, response=resp)

    monkeypatch.setattr(httpx, "post", fake_post)

    telegram.log.disabled = False
    with caplog.at_level(logging.ERROR, logger="app.notifications.telegram"):
        assert telegram._send_direct("oi") is False

    joined = "\n".join(r.getMessage() for r in caplog.records)
    assert secret not in joined
    assert "/bot" not in joined
    assert "HTTPStatusError" in joined
    assert "status=401" in joined
