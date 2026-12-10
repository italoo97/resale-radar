"""Camada de banco. SQLite no MVP; SQL simples para migrar para Postgres depois."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    site TEXT NOT NULL,
    url TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    gtin TEXT,
    image TEXT,
    target_price REAL,
    last_price REAL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS price_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL REFERENCES products(id),
    price REAL NOT NULL,
    seen_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_hist_prod ON price_history(product_id, seen_at);
CREATE TABLE IF NOT EXISTS deals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL REFERENCES products(id),
    buy_price REAL NOT NULL,
    best_channel TEXT,
    market_price REAL,
    profit REAL,
    margin REAL,
    details TEXT,
    alerted INTEGER DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS kv (
    key TEXT PRIMARY KEY,
    value TEXT
);
"""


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
    conn.execute("PRAGMA journal_mode=WAL")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init(conn) -> None:
    conn.executescript(SCHEMA)


def upsert_product(conn, site: str, url: str, title: str, price: float,
                   gtin: str | None = None, image: str | None = None,
                   target_price: float | None = None) -> int:
    ts = now()
    row = conn.execute("SELECT id FROM products WHERE url=?", (url,)).fetchone()
    if row:
        pid = row["id"]
        conn.execute(
            """UPDATE products SET title=?, gtin=COALESCE(?, gtin), image=COALESCE(?, image),
               target_price=COALESCE(?, target_price), last_price=?, updated_at=? WHERE id=?""",
            (title, gtin, image, target_price, price, ts, pid),
        )
    else:
        cur = conn.execute(
            """INSERT INTO products(site,url,title,gtin,image,target_price,last_price,created_at,updated_at)
               VALUES(?,?,?,?,?,?,?,?,?)""",
            (site, url, title, gtin, image, target_price, price, ts, ts),
        )
        pid = cur.lastrowid
    return pid


def history_prices(conn, product_id: int, days: int) -> list[float]:
    rows = conn.execute(
        "SELECT price FROM price_history WHERE product_id=? AND seen_at>=? ORDER BY seen_at",
        (product_id, ago(days=days)),
    ).fetchall()
    return [r["price"] for r in rows]


def add_price(conn, product_id: int, price: float) -> None:
    conn.execute("INSERT INTO price_history(product_id,price,seen_at) VALUES(?,?,?)",
                 (product_id, price, now()))


def recent_deal(conn, product_id: int, hours: int):
    return conn.execute(
        "SELECT * FROM deals WHERE product_id=? AND alerted=1 AND created_at>=? ORDER BY created_at DESC LIMIT 1",
        (product_id, ago(hours=hours)),
    ).fetchone()


def kv_get(conn, key: str) -> str | None:
    r = conn.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
    return r["value"] if r else None


def kv_set(conn, key: str, value: str) -> None:
    conn.execute("INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                 (key, value))
