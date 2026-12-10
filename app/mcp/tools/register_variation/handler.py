"""Handler: register_variation."""
from __future__ import annotations

from typing import Any

from app.mcp import service


def handle(class_id: int, name: str, gtin: str | None = None) -> dict[str, Any]:
    return service.register_variation(class_id, name, gtin)
