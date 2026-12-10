"""Camada de dados (SQLAlchemy + helpers do catálogo)."""
from app.database.db import *  # noqa: F403
from app.database.models import (  # noqa: F401
    Base,
    Deal,
    Kv,
    Listing,
    PriceHistory,
    ProductClass,
    Variation,
)
