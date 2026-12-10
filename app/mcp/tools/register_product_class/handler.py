"""Handler: register_product_class."""
from __future__ import annotations

from typing import Any

from app.mcp import service


def handle(name: str) -> dict[str, Any]:
    return service.register_product_class(name)
