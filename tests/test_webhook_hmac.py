"""Assinatura do webhook DO → runner."""
from __future__ import annotations

from datetime import datetime, timezone

from app.security.hmac_webhook import sign, verify


def test_sign_and_verify_roundtrip():
    secret = "s3cret"
    ts = datetime.now(timezone.utc).isoformat()
    body = '{"action":"hunt-once"}'
    sig = f"sha256={sign(secret, ts, body)}"
    assert verify(secret, ts, body, sig)
    assert not verify(secret, ts, body, "sha256=deadbeef")
    assert not verify(secret, ts, '{"other":1}', sig)
