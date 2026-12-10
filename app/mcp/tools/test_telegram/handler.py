"""Handler: test_telegram."""
from __future__ import annotations

from app.mcp import ops


def handle() -> dict:
    return ops.test_telegram()
