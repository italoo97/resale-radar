"""Handler: run_hunt_once (guarded)."""
from __future__ import annotations

from app.mcp import ops


def handle(confirm: bool = False) -> dict:
    return ops.run_hunt_once(confirm=confirm)
