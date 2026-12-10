"""Compat: reexporta service + server (imports antigos `app.mcp.catalog`)."""
from app.mcp.server import main, mcp
from app.mcp.service import (
    list_catalog,
    list_catalog_impl,
    register_listing,
    register_listing_impl,
    register_product_class,
    register_product_class_impl,
    register_variation,
    register_variation_impl,
)

__all__ = [
    "mcp",
    "main",
    "register_product_class",
    "register_variation",
    "register_listing",
    "list_catalog",
    "register_product_class_impl",
    "register_variation_impl",
    "register_listing_impl",
    "list_catalog_impl",
]
