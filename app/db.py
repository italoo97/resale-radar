"""Camada de banco. Catálogo: product_class → variation → listing → price_history."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import config

def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ago(hours: float = 0, days: float = 0) -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=hours, days=days)).isoformat(timespec="seconds")


@contextmanager
def connect(path: str | None = None):
    path = path or config.DB_PATH
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA journal_mode=WAL")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _table_exists(conn, name: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def _columns(conn, table: str) -> set[str]:
    if not _table_exists(conn, table):
        return set()
    return {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def _ensure_catalog_price_and_deals(conn) -> None:
    """Se price_history/deals ainda forem o schema flat (product_id), renomeia e recria."""
    hist_cols = _columns(conn, "price_history")
    if hist_cols and "listing_id" not in hist_cols and "product_id" in hist_cols:
        conn.execute("ALTER TABLE price_history RENAME TO price_history_legacy")
        conn.execute(
            """CREATE TABLE price_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                listing_id INTEGER NOT NULL REFERENCES listings(id),
                price REAL NOT NULL,
                seen_at TEXT NOT NULL
            )"""
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS ix_hist_listing ON price_history(listing_id, seen_at)"
        )

    deal_cols = _columns(conn, "deals")
    if deal_cols and "listing_id" not in deal_cols and "product_id" in deal_cols:
        conn.execute("ALTER TABLE deals RENAME TO deals_legacy")
        conn.execute(
            """CREATE TABLE deals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                listing_id INTEGER NOT NULL REFERENCES listings(id),
                variation_id INTEGER REFERENCES variations(id),
                buy_price REAL NOT NULL,
                best_channel TEXT,
                market_price REAL,
                profit REAL,
                margin REAL,
                details TEXT,
                alerted INTEGER DEFAULT 0,
                created_at TEXT NOT NULL
            )"""
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS ix_deals_listing ON deals(listing_id, created_at)"
        )


def _migrate_legacy_products(conn) -> int:
    """Converte tabela flat `products` para class → variation → listing + histórico/deals."""
    if not _table_exists(conn, "products"):
        return 0
    if kv_get(conn, "schema_catalog_v2") == "1":
        return 0

    _ensure_catalog_price_and_deals(conn)

    rows = conn.execute("SELECT * FROM products").fetchall()
    ts = now()
    prod_to_listing: dict[int, int] = {}

    for p in rows:
        # Reuse listing if URL already migrated
        existing = conn.execute("SELECT id, variation_id FROM listings WHERE url=?", (p["url"],)).fetchone()
        if existing:
            prod_to_listing[p["id"]] = existing["id"]
            continue
        cur = conn.execute(
            "INSERT INTO product_classes(name, created_at, updated_at) VALUES(?,?,?)",
            (p["title"], p["created_at"] or ts, p["updated_at"] or ts),
        )
        class_id = cur.lastrowid
        cur = conn.execute(
            """INSERT INTO variations(class_id, name, gtin, created_at, updated_at)
               VALUES(?,?,?,?,?)""",
            (class_id, "default", p["gtin"], p["created_at"] or ts, p["updated_at"] or ts),
        )
        variation_id = cur.lastrowid
        cur = conn.execute(
            """INSERT INTO listings(variation_id, site, url, title, image, target_price,
               last_price, enabled, created_at, updated_at)
               VALUES(?,?,?,?,?,?,?,1,?,?)""",
            (variation_id, p["site"], p["url"], p["title"], p["image"],
             p["target_price"], p["last_price"], p["created_at"] or ts, p["updated_at"] or ts),
        )
        prod_to_listing[p["id"]] = cur.lastrowid

    if _table_exists(conn, "price_history_legacy"):
        for h in conn.execute("SELECT product_id, price, seen_at FROM price_history_legacy").fetchall():
            lid = prod_to_listing.get(h["product_id"])
            if lid:
                conn.execute(
                    "INSERT INTO price_history(listing_id, price, seen_at) VALUES(?,?,?)",
                    (lid, h["price"], h["seen_at"]),
                )
        conn.execute("DROP TABLE price_history_legacy")

    if _table_exists(conn, "deals_legacy"):
        for d in conn.execute("SELECT * FROM deals_legacy").fetchall():
            lid = prod_to_listing.get(d["product_id"])
            if not lid:
                continue
            var = conn.execute("SELECT variation_id FROM listings WHERE id=?", (lid,)).fetchone()
            conn.execute(
                """INSERT INTO deals(listing_id, variation_id, buy_price, best_channel,
                   market_price, profit, margin, details, alerted, created_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (lid, var["variation_id"] if var else None, d["buy_price"], d["best_channel"],
                 d["market_price"], d["profit"], d["margin"], d["details"], d["alerted"],
                 d["created_at"]),
            )
        conn.execute("DROP TABLE deals_legacy")

    kv_set(conn, "schema_catalog_v2", "1")
    return len(prod_to_listing)


def init(conn) -> None:
    # Tabelas de catálogo primeiro (listings referenciadas por history/deals).
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS product_classes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS variations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            class_id INTEGER NOT NULL REFERENCES product_classes(id),
            name TEXT NOT NULL,
            gtin TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(class_id, name)
        );
        CREATE INDEX IF NOT EXISTS ix_var_class ON variations(class_id);
        CREATE TABLE IF NOT EXISTS listings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            variation_id INTEGER NOT NULL REFERENCES variations(id),
            site TEXT NOT NULL,
            url TEXT NOT NULL UNIQUE,
            title TEXT NOT NULL,
            image TEXT,
            target_price REAL,
            last_price REAL,
            enabled INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS ix_list_var ON listings(variation_id);
        CREATE INDEX IF NOT EXISTS ix_list_enabled ON listings(enabled);
        CREATE TABLE IF NOT EXISTS kv (
            key TEXT PRIMARY KEY,
            value TEXT
        );
        """
    )
    # Se já existir history/deals legado, sobe para listing_id antes do CREATE IF NOT EXISTS inútil.
    _ensure_catalog_price_and_deals(conn)
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS price_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            listing_id INTEGER NOT NULL REFERENCES listings(id),
            price REAL NOT NULL,
            seen_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS ix_hist_listing ON price_history(listing_id, seen_at);
        CREATE TABLE IF NOT EXISTS deals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            listing_id INTEGER NOT NULL REFERENCES listings(id),
            variation_id INTEGER REFERENCES variations(id),
            buy_price REAL NOT NULL,
            best_channel TEXT,
            market_price REAL,
            profit REAL,
            margin REAL,
            details TEXT,
            alerted INTEGER DEFAULT 0,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS ix_deals_listing ON deals(listing_id, created_at);
        """
    )
    _migrate_legacy_products(conn)


# ---------- catálogo ----------

def create_product_class(conn, name: str) -> int:
    ts = now()
    cur = conn.execute(
        "INSERT INTO product_classes(name, created_at, updated_at) VALUES(?,?,?)",
        (name, ts, ts),
    )
    return cur.lastrowid


def create_variation(conn, class_id: int, name: str, gtin: str | None = None) -> int:
    ts = now()
    cur = conn.execute(
        """INSERT INTO variations(class_id, name, gtin, created_at, updated_at)
           VALUES(?,?,?,?,?)""",
        (class_id, name, gtin, ts, ts),
    )
    return cur.lastrowid


def create_listing(conn, variation_id: int, site: str, url: str, title: str,
                   image: str | None = None, target_price: float | None = None,
                   enabled: bool = True) -> int:
    ts = now()
    cur = conn.execute(
        """INSERT INTO listings(variation_id, site, url, title, image, target_price,
           last_price, enabled, created_at, updated_at)
           VALUES(?,?,?,?,?,?,NULL,?,?,?)""",
        (variation_id, site, url, title, image, target_price, 1 if enabled else 0, ts, ts),
    )
    return cur.lastrowid


def get_listing_by_url(conn, url: str):
    return conn.execute("SELECT * FROM listings WHERE url=?", (url,)).fetchone()


def listing_context(conn, listing_id: int):
    """Listing + variation + class (para Motor 2 / Telegram)."""
    return conn.execute(
        """SELECT l.id, l.variation_id, l.site, l.url, l.title, l.image, l.target_price,
                  l.last_price, l.enabled, v.name AS variation_name, v.gtin,
                  c.name AS class_name, c.id AS class_id
           FROM listings l
           JOIN variations v ON v.id=l.variation_id
           JOIN product_classes c ON c.id=v.class_id
           WHERE l.id=?""",
        (listing_id,),
    ).fetchone()


def upsert_scraped_listing(conn, site: str, url: str, title: str, price: float,
                           gtin: str | None = None, image: str | None = None,
                           target_price: float | None = None) -> int:
    """Garante class/variation/listing para um scrape (provisório até MCP registrar)."""
    ts = now()
    row = get_listing_by_url(conn, url)
    if row:
        lid = row["id"]
        conn.execute(
            """UPDATE listings SET title=?, image=COALESCE(?, image),
               target_price=COALESCE(?, target_price), last_price=?, updated_at=? WHERE id=?""",
            (title, image, target_price, price, ts, lid),
        )
        if gtin:
            conn.execute(
                "UPDATE variations SET gtin=COALESCE(gtin, ?), updated_at=? WHERE id=?",
                (gtin, ts, row["variation_id"]),
            )
        return lid

    class_id = create_product_class(conn, title)
    variation_id = create_variation(conn, class_id, "default", gtin)
    lid = create_listing(conn, variation_id, site, url, title, image, target_price, enabled=True)
    conn.execute("UPDATE listings SET last_price=?, updated_at=? WHERE id=?", (price, ts, lid))
    return lid


def upsert_product(conn, site: str, url: str, title: str, price: float,
                   gtin: str | None = None, image: str | None = None,
                   target_price: float | None = None) -> int:
    """Alias: devolve listing_id (antes product_id)."""
    return upsert_scraped_listing(conn, site, url, title, price, gtin, image, target_price)


def history_prices(conn, listing_id: int, days: int) -> list[float]:
    rows = conn.execute(
        "SELECT price FROM price_history WHERE listing_id=? AND seen_at>=? ORDER BY seen_at",
        (listing_id, ago(days=days)),
    ).fetchall()
    return [r["price"] for r in rows]


def add_price(conn, listing_id: int, price: float) -> None:
    conn.execute(
        "INSERT INTO price_history(listing_id, price, seen_at) VALUES(?,?,?)",
        (listing_id, price, now()),
    )


def recent_deal(conn, listing_id: int, hours: int):
    return conn.execute(
        """SELECT * FROM deals WHERE listing_id=? AND alerted=1 AND created_at>=?
           ORDER BY created_at DESC LIMIT 1""",
        (listing_id, ago(hours=hours)),
    ).fetchone()


def insert_deal(conn, listing_id: int, variation_id: int | None, buy_price: float,
                best_channel, market_price, profit, margin, details: str, alerted: int) -> None:
    conn.execute(
        """INSERT INTO deals(listing_id, variation_id, buy_price, best_channel, market_price,
           profit, margin, details, alerted, created_at)
           VALUES(?,?,?,?,?,?,?,?,?,?)""",
        (listing_id, variation_id, buy_price, best_channel, market_price, profit, margin,
         details, alerted, now()),
    )


def kv_get(conn, key: str) -> str | None:
    r = conn.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
    return r["value"] if r else None


def kv_set(conn, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )
