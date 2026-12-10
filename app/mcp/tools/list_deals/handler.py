"""Handler: list_deals."""
from __future__ import annotations

from app.mcp import ops


def handle(only_good: bool = True, limit: int = 50) -> dict:
    return ops.list_deals(only_good=only_good, limit=limit)
