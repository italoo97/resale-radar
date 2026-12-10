"""Banco v1 legado (sem alembic_version) migra até o catálogo v2 sem perder dados."""
from __future__ import annotations

import json
import os
import tempfile

from alembic import command
from sqlalchemy import create_engine, inspect, text

os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "stamp.db")
os.environ.pop("DATABASE_URL", None)

from app import config  # noqa: E402
from app.database import session as session_mod  # noqa: E402

config.DATABASE_URL = ""

V1_DATA = [
    "INSERT INTO product_classes VALUES (1, 'iPhone 15', 't', 't')",
    "INSERT INTO product_classes VALUES (2, 'iphone  15', 't', 't')",  # duplicado após normalizar
    "INSERT INTO variations VALUES (1, 1, '128GB', '7891000100103', 't', 't')",
    "INSERT INTO variations VALUES (2, 2, 'sem link', NULL, 't', 't')",
    "INSERT INTO listings VALUES (7, 1, 'amazon', 'https://www.amazon.com.br/ip15', 'iPhone 15 128GB',"
    " NULL, 4999.9, 4599.9, 1, '2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00')",
    "INSERT INTO price_history VALUES (1, 7, 4999.9, '2026-12-01T00:00:00+00:00')",
    "INSERT INTO price_history VALUES (2, 7, 3899.9, '2026-12-02T00:00:00+00:00')",
    "INSERT INTO kv VALUES ('sync_wm_price_history', '2')",
]


def test_legacy_v1_without_version_table_upgrades_to_v2_with_data(tmp_path):
    path = tmp_path / "legacy.db"
    url = f"sqlite:///{path}"
    cfg = session_mod._alembic_cfg(url)
    command.upgrade(cfg, "20261210_0001")
    engine = create_engine(url, future=True)
    details = json.dumps({"reason": "21% abaixo da média (R$ 4949.90)", "channels": [
        {"channel": "Mercado Livre", "market_price": 5200, "net": 4466, "profit": 566.1,
         "margin": 0.1452, "samples": 9}]})
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE alembic_version"))  # simula legado sem version table
        for sql in V1_DATA:
            conn.execute(text(sql))
        conn.execute(text("INSERT INTO deals VALUES (1, 7, 1, 3899.9, 'Mercado Livre', 5200, 566.1,"
                          " 0.1452, :d, 1, '2026-12-02T00:00:00+00:00')"), {"d": details})

    session_mod._run_alembic_upgrade(engine, url)

    with engine.connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "20261211_0003"
        tables = set(inspect(engine).get_table_names())
        assert {"products", "variations", "price_history", "deals", "market_quotes"} <= tables
        assert "listings" not in tables and "product_classes" not in tables
        names = conn.execute(text("SELECT name_norm FROM products ORDER BY id")).scalars().all()
        assert names == ["iphone 15", "iphone 15 #2"]
        v = conn.execute(text("SELECT * FROM variations")).mappings().one()
        assert (v["id"], v["product_id"], v["name"], v["store"]) == (7, 1, "128GB", "amazon.com.br")
        assert v["last_price_cents"] == 459990 and v["gtin"] == "7891000100103"
        assert conn.execute(text("SELECT price_cents FROM price_history ORDER BY id")).scalars().all() \
            == [499990, 389990]
        d = conn.execute(text("SELECT * FROM deals")).mappings().one()
        assert d["variation_id"] == 7 and d["alert_status"] == "sent" and d["reason_code"] == "below_normal"
        q = conn.execute(text("SELECT * FROM market_quotes")).mappings().one()
        assert q["channel"] == "Mercado Livre" and q["profit_cents"] == 56610 and q["margin_bp"] == 1452
        # watermarks zerados: a réplica recriada recebe tudo de novo
        assert conn.execute(text("SELECT count(*) FROM kv WHERE key LIKE 'sync_wm_%'")).scalar() == 0
    engine.dispose()
