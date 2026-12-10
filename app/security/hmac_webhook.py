"""Verificação HMAC do webhook Cron → runner."""
from __future__ import annotations

import hashlib
import hmac
import time
from datetime import datetime


def sign(secret: str, timestamp: str, body: str) -> str:
    msg = f"{timestamp}.{body}".encode()
    return hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()


def verify(
    secret: str,
    timestamp: str,
    body: str,
    signature_header: str,
    *,
    max_skew_seconds: int = 300,
) -> bool:
    """Valida `sha256=<hex>` e skew de relógio."""
    if not secret or not timestamp or not signature_header:
        return False
    try:
        ts = datetime.fromisoformat(timestamp.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return False
    if abs(time.time() - ts) > max_skew_seconds:
        return False
    expected = sign(secret, timestamp, body)
    given = signature_header.removeprefix("sha256=").strip()
    return hmac.compare_digest(expected, given)
