"""Handler: register_listing."""
from __future__ import annotations

from typing import Any

from app.mcp import service


def handle(
    variation_id: int,
    site: str,
    url: str,
    title: str,
    image: str | None = None,
    target_price: float | None = None,
    enabled: bool = True,
) -> dict[str, Any]:
    return service.register_listing(
        variation_id, site, url, title, image, target_price, enabled
    )
