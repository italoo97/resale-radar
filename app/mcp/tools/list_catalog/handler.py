"""Handler: list_catalog."""
from __future__ import annotations

from typing import Any

from app.mcp import service


def handle(class_id: int | None = None) -> dict[str, Any]:
    return service.list_catalog(class_id)
