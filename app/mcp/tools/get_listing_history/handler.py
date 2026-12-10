"""Handler: get_listing_history."""
from __future__ import annotations

from app.mcp import ops


def handle(listing_id: int) -> dict:
    return ops.get_listing_history(listing_id)
