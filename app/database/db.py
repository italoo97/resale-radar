"""Compat: reexporta session + repository (imports antigos `app.database.db`)."""
from app.database.models import (  # noqa: F401
    Base,
    Deal,
    Kv,
    Listing,
    PriceHistory,
    ProductClass,
    Variation,
)
from app.database.repository import (  # noqa: F401
    add_price,
    count_table,
    create_listing,
    create_product_class,
    create_variation,
    get_listing_by_url,
    history_prices,
    insert_deal,
    kv_get,
    kv_set,
    list_active_listings,
    listing_context,
    recent_deal,
    record_listing_observation,
    upsert_product,
    upsert_scraped_listing,
)
from app.database.session import (  # noqa: F401
    SessionLocal,
    ago,
    connect,
    database_url,
    get_engine,
    init,
    normalize_database_url,
    now,
    upgrade_to_head,
)
