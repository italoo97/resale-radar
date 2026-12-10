"""Camada de dados (SQLAlchemy + helpers do catálogo)."""
from .db import *  # noqa: F403
from .models import (  # noqa: F401
    Base,
    Deal,
    Kv,
    Listing,
    PriceHistory,
    ProductClass,
    Variation,
)
