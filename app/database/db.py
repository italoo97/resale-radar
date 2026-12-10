"""Sessão SQLAlchemy + helpers do catálogo. Engine via DATABASE_URL (SQLite hoje)."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import create_engine, event, func, inspect, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app import config
from app.database.models import (
    Base,
    Deal,
    Kv,
    Listing,
    PriceHistory,
    ProductClass,
    Variation,
)

_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ago(hours: float = 0, days: float = 0) -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=hours, days=days)).isoformat(timespec="seconds")


def database_url(path: str | None = None) -> str:
    """URL SQLAlchemy. Prefere DATABASE_URL; senão sqlite em DB_PATH."""
    if not path and config.DATABASE_URL:
        return config.DATABASE_URL
    db_path = Path(path or config.DB_PATH)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    # Absolute path → quatro barras no sqlite URL
    return f"sqlite:///{db_path.resolve()}"


def get_engine(url: str | None = None, *, reset: bool = False) -> Engine:
    global _engine, _SessionLocal
    if reset:
        if _engine is not None:
            _engine.dispose()
        _engine = None
        _SessionLocal = None
    if _engine is None:
        u = url or database_url()
        connect_args = {"check_same_thread": False} if u.startswith("sqlite") else {}
        _engine = create_engine(u, future=True, connect_args=connect_args)
        if u.startswith("sqlite"):
            @event.listens_for(_engine, "connect")
            def _fk(dbapi_conn, _connection_record):  # noqa: ANN001
                dbapi_conn.execute("PRAGMA foreign_keys=ON")
        _SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False, future=True)
    return _engine


def SessionLocal() -> Session:
    get_engine()
    assert _SessionLocal is not None
    return _SessionLocal()


@contextmanager
def connect(path: str | None = None):
    """Context manager de Session (nome legado `connect`)."""
    if path:
        get_engine(database_url(path), reset=True)
    else:
        get_engine()
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _alembic_cfg(url: str | None = None):
    from alembic.config import Config

    root = Path(__file__).resolve().parents[2]
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "alembic"))
    cfg.set_main_option("sqlalchemy.url", url or database_url())
    return cfg


def upgrade_to_head(url: str | None = None) -> None:
    """Aplica migrations Alembic até head (baseline do catálogo)."""
    from alembic import command

    engine = get_engine(url)
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    cfg = _alembic_cfg(str(engine.url))
    if "alembic_version" not in tables and "product_classes" in tables:
        # Schema já existia (create manual) — só marca baseline.
        command.stamp(cfg, "head")
    else:
        command.upgrade(cfg, "head")


def _migrate_legacy_products(session: Session) -> int:
    """Copia tabela flat `products` (MVP antigo) para o catálogo, se ainda houver."""
    bind = session.get_bind()
    insp = inspect(bind)
    if "products" not in insp.get_table_names():
        return 0
    if kv_get(session, "schema_catalog_v2") == "1":
        return 0

    rows = session.execute(text("SELECT * FROM products")).mappings().all()
    ts = now()
    prod_to_listing: dict[int, int] = {}

    for p in rows:
        existing = session.scalar(select(Listing).where(Listing.url == p["url"]))
        if existing:
            prod_to_listing[p["id"]] = existing.id
            continue
        pc = ProductClass(name=p["title"], created_at=p["created_at"] or ts, updated_at=p["updated_at"] or ts)
        session.add(pc)
        session.flush()
        var = Variation(
            class_id=pc.id, name="default", gtin=p["gtin"],
            created_at=p["created_at"] or ts, updated_at=p["updated_at"] or ts,
        )
        session.add(var)
        session.flush()
        listing = Listing(
            variation_id=var.id, site=p["site"], url=p["url"], title=p["title"],
            image=p["image"], target_price=p["target_price"], last_price=p["last_price"],
            enabled=1, created_at=p["created_at"] or ts, updated_at=p["updated_at"] or ts,
        )
        session.add(listing)
        session.flush()
        prod_to_listing[p["id"]] = listing.id

    tables = set(insp.get_table_names())
    if "price_history_legacy" in tables:
        for h in session.execute(
            text("SELECT product_id, price, seen_at FROM price_history_legacy")
        ).mappings():
            lid = prod_to_listing.get(h["product_id"])
            if lid:
                session.add(PriceHistory(listing_id=lid, price=h["price"], seen_at=h["seen_at"]))
        session.execute(text("DROP TABLE price_history_legacy"))

    if "deals_legacy" in tables:
        for d in session.execute(text("SELECT * FROM deals_legacy")).mappings():
            lid = prod_to_listing.get(d["product_id"])
            if not lid:
                continue
            listing = session.get(Listing, lid)
            session.add(Deal(
                listing_id=lid,
                variation_id=listing.variation_id if listing else None,
                buy_price=d["buy_price"],
                best_channel=d["best_channel"],
                market_price=d["market_price"],
                profit=d["profit"],
                margin=d["margin"],
                details=d["details"],
                alerted=d["alerted"],
                created_at=d["created_at"],
            ))
        session.execute(text("DROP TABLE deals_legacy"))

    # Histórico legado ainda em price_history com product_id? (DB pré-catalog)
    hist_cols = {c["name"] for c in insp.get_columns("price_history")} if "price_history" in tables else set()
    if "product_id" in hist_cols and "listing_id" not in hist_cols:
        # Não deve ocorrer após Alembic; ignorado — baseline já é listing_id.
        pass

    kv_set(session, "schema_catalog_v2", "1")
    session.flush()
    return len(prod_to_listing)


def init(session: Session | None = None) -> None:
    """Garante schema via Alembic + migração de dados legados."""
    upgrade_to_head()
    own = session is None
    if own:
        session = SessionLocal()
    assert session is not None
    try:
        _migrate_legacy_products(session)
        if own:
            session.commit()
    except Exception:
        if own:
            session.rollback()
        raise
    finally:
        if own:
            session.close()


# ---------- catálogo ----------

def create_product_class(session: Session, name: str) -> int:
    ts = now()
    obj = ProductClass(name=name, created_at=ts, updated_at=ts)
    session.add(obj)
    session.flush()
    return obj.id


def create_variation(session: Session, class_id: int, name: str, gtin: str | None = None) -> int:
    ts = now()
    obj = Variation(class_id=class_id, name=name, gtin=gtin, created_at=ts, updated_at=ts)
    session.add(obj)
    session.flush()
    return obj.id


def create_listing(session: Session, variation_id: int, site: str, url: str, title: str,
                   image: str | None = None, target_price: float | None = None,
                   enabled: bool = True) -> int:
    ts = now()
    obj = Listing(
        variation_id=variation_id, site=site, url=url, title=title, image=image,
        target_price=target_price, last_price=None, enabled=1 if enabled else 0,
        created_at=ts, updated_at=ts,
    )
    session.add(obj)
    session.flush()
    return obj.id


def get_listing_by_url(session: Session, url: str) -> Listing | None:
    return session.scalar(select(Listing).where(Listing.url == url))


def listing_context(session: Session, listing_id: int) -> dict | None:
    """Listing + variation + class como dict (Motor 2 / Telegram)."""
    listing = session.get(Listing, listing_id)
    if not listing:
        return None
    var = listing.variation
    cls = var.product_class
    return {
        "id": listing.id,
        "variation_id": listing.variation_id,
        "site": listing.site,
        "url": listing.url,
        "title": listing.title,
        "image": listing.image,
        "target_price": listing.target_price,
        "last_price": listing.last_price,
        "enabled": listing.enabled,
        "variation_name": var.name,
        "gtin": var.gtin,
        "class_name": cls.name,
        "class_id": cls.id,
    }


def upsert_scraped_listing(session: Session, site: str, url: str, title: str, price: float,
                           gtin: str | None = None, image: str | None = None,
                           target_price: float | None = None) -> int:
    ts = now()
    row = get_listing_by_url(session, url)
    if row:
        row.title = title
        if image is not None:
            row.image = image
        if target_price is not None and row.target_price is None:
            row.target_price = target_price
        row.last_price = price
        row.updated_at = ts
        if gtin and row.variation.gtin is None:
            row.variation.gtin = gtin
            row.variation.updated_at = ts
        session.flush()
        return row.id

    class_id = create_product_class(session, title)
    variation_id = create_variation(session, class_id, "default", gtin)
    lid = create_listing(session, variation_id, site, url, title, image, target_price, enabled=True)
    listing = session.get(Listing, lid)
    assert listing is not None
    listing.last_price = price
    listing.updated_at = ts
    session.flush()
    return lid


def upsert_product(session: Session, site: str, url: str, title: str, price: float,
                   gtin: str | None = None, image: str | None = None,
                   target_price: float | None = None) -> int:
    return upsert_scraped_listing(session, site, url, title, price, gtin, image, target_price)


def history_prices(session: Session, listing_id: int, days: int) -> list[float]:
    rows = session.scalars(
        select(PriceHistory.price)
        .where(PriceHistory.listing_id == listing_id, PriceHistory.seen_at >= ago(days=days))
        .order_by(PriceHistory.seen_at)
    ).all()
    return list(rows)


def add_price(session: Session, listing_id: int, price: float) -> None:
    session.add(PriceHistory(listing_id=listing_id, price=price, seen_at=now()))
    session.flush()


def recent_deal(session: Session, listing_id: int, hours: int) -> Deal | None:
    return session.scalar(
        select(Deal)
        .where(
            Deal.listing_id == listing_id,
            Deal.alerted == 1,
            Deal.created_at >= ago(hours=hours),
        )
        .order_by(Deal.created_at.desc())
        .limit(1)
    )


def insert_deal(session: Session, listing_id: int, variation_id: int | None, buy_price: float,
                best_channel, market_price, profit, margin, details: str, alerted: int) -> None:
    session.add(Deal(
        listing_id=listing_id,
        variation_id=variation_id,
        buy_price=buy_price,
        best_channel=best_channel,
        market_price=market_price,
        profit=profit,
        margin=margin,
        details=details,
        alerted=alerted,
        created_at=now(),
    ))
    session.flush()


def kv_get(session: Session, key: str) -> str | None:
    row = session.get(Kv, key)
    return row.value if row else None


def kv_set(session: Session, key: str, value: str) -> None:
    row = session.get(Kv, key)
    if row:
        row.value = value
    else:
        session.add(Kv(key=key, value=value))
    session.flush()


def count_table(session: Session, model) -> int:
    return int(session.scalar(select(func.count()).select_from(model)) or 0)


# Re-export models for convenience
__all__ = [
    "Base", "ProductClass", "Variation", "Listing", "PriceHistory", "Deal", "Kv",
    "connect", "init", "upgrade_to_head", "database_url", "get_engine", "SessionLocal",
    "now", "ago",
    "create_product_class", "create_variation", "create_listing",
    "get_listing_by_url", "listing_context", "upsert_scraped_listing", "upsert_product",
    "history_prices", "add_price", "recent_deal", "insert_deal", "kv_get", "kv_set",
    "count_table",
]
