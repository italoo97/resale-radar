"""catalog v2: produto → variação (loja + link + último preço) → histórico

Revision ID: 20261211_0003
Revises: 20261210_0002
Create Date: 2026-12-11

SDD-001 §4. Junta `variations` + `listings` numa tabela só (`variations`), renomeia
`product_classes` → `products`, dinheiro em centavos, `deals.details` (JSON) → `market_quotes`.

- SQLite (fonte da verdade): copia os dados preservando os ids de listing (viram ids de
  variação, então histórico e deals continuam apontando para o lugar certo) e zera os
  watermarks do sync, para a réplica receber tudo de novo.
- Postgres (réplica Supabase): recria vazio; o próximo sync reenvia tudo.
"""
from __future__ import annotations

import json
import logging
import re
import unicodedata
from typing import Sequence, Union
from urllib.parse import urlparse

import sqlalchemy as sa
from alembic import op

revision: str = "20261211_0003"
down_revision: Union[str, Sequence[str], None] = "20261210_0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

log = logging.getLogger("alembic.catalog_v2")

TS = sa.String().with_variant(sa.TIMESTAMP(timezone=True), "postgresql")
OLD = ("deals", "price_history", "listings", "variations", "product_classes")
NEW = ("products", "variations", "price_history", "deals", "market_quotes")


def _norm(name: str) -> str:
    # Cópia congelada de app.core.matching.normalize (migração não importa código vivo).
    t = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    t = re.sub(r"[^a-z0-9 ]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _cents(v) -> int | None:
    return None if v is None else int(round(float(v) * 100))


def _create(suffix: str) -> None:
    """Cria as tabelas v2 com sufixo (`_v2` durante a cópia, depois renomeia)."""
    s = suffix
    auto = {"sqlite_autoincrement": True}
    op.create_table(
        f"products{s}",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("name_norm", sa.String(200), nullable=False),
        sa.Column("archived_at", TS, nullable=True),
        sa.Column("created_by", sa.String(80), nullable=False, server_default="system"),
        sa.Column("updated_by", sa.String(80), nullable=False, server_default="system"),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
        sa.UniqueConstraint("name_norm", name="uq_products_name_norm"),
        **auto,
    )
    op.create_table(
        f"variations{s}",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey(f"products{s}.id", ondelete="RESTRICT"),
                  nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("gtin", sa.String(14), nullable=True),
        sa.Column("store", sa.String(120), nullable=False),
        sa.Column("url", sa.String(2048), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("image_url", sa.String(2048), nullable=True),
        sa.Column("target_price_cents", sa.Integer(), nullable=True),
        sa.Column("last_price_cents", sa.Integer(), nullable=True),
        sa.Column("last_seen_at", TS, nullable=True),
        sa.Column("last_status", sa.String(20), nullable=False, server_default="never"),
        sa.Column("consecutive_failures", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("archived_at", TS, nullable=True),
        sa.Column("created_by", sa.String(80), nullable=False, server_default="system"),
        sa.Column("updated_by", sa.String(80), nullable=False, server_default="system"),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
        sa.UniqueConstraint("url", name="uq_variations_url"),
        sa.CheckConstraint("target_price_cents IS NULL OR target_price_cents > 0", name="ck_var_target"),
        sa.CheckConstraint("last_price_cents IS NULL OR last_price_cents > 0", name="ck_var_last"),
        sa.CheckConstraint("last_status IN ('never', 'ok', 'out_of_stock', 'error')", name="ck_var_status"),
        **auto,
    )
    op.create_table(
        f"price_history{s}",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("variation_id", sa.Integer(),
                  sa.ForeignKey(f"variations{s}.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("price_cents", sa.Integer(), nullable=False),
        sa.Column("in_stock", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("seen_at", TS, nullable=False),
        sa.CheckConstraint("price_cents > 0", name="ck_hist_price"),
        **auto,
    )
    op.create_table(
        f"deals{s}",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("variation_id", sa.Integer(),
                  sa.ForeignKey(f"variations{s}.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("buy_price_cents", sa.Integer(), nullable=False),
        sa.Column("reason_code", sa.String(20), nullable=False),
        sa.Column("reason", sa.String(300), nullable=False),
        sa.Column("normal_price_cents", sa.Integer(), nullable=True),
        sa.Column("min_price_cents", sa.Integer(), nullable=True),
        sa.Column("market_price_cents", sa.Integer(), nullable=True),
        sa.Column("alert_status", sa.String(10), nullable=False, server_default="pending"),
        sa.Column("alerted_at", TS, nullable=True),
        sa.Column("created_at", TS, nullable=False),
        sa.CheckConstraint(
            "reason_code IN ('target_price', 'historic_low', 'below_normal', 'below_market')",
            name="ck_deal_reason"),
        sa.CheckConstraint("alert_status IN ('skipped', 'pending', 'sent', 'failed')", name="ck_deal_alert"),
        **auto,
    )
    op.create_table(
        f"market_quotes{s}",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("deal_id", sa.Integer(), sa.ForeignKey(f"deals{s}.id", ondelete="RESTRICT"),
                  nullable=False),
        sa.Column("channel", sa.String(40), nullable=False),
        sa.Column("median_price_cents", sa.Integer(), nullable=False),
        sa.Column("net_cents", sa.Integer(), nullable=False),
        sa.Column("profit_cents", sa.Integer(), nullable=False),
        sa.Column("margin_bp", sa.Integer(), nullable=False),
        sa.Column("samples", sa.Integer(), nullable=False),
        sa.Column("best_url", sa.String(2048), nullable=True),
        **auto,
    )


def _indexes() -> None:
    op.create_index("ix_var_product", "variations", ["product_id"])
    op.create_index("ix_var_gtin", "variations", ["gtin"])
    op.create_index("ix_var_active", "variations", ["enabled", "archived_at"])
    op.create_index("ix_var_updated", "variations", ["updated_at"])
    op.create_index("ix_hist_var_seen", "price_history", ["variation_id", "seen_at"])
    op.create_index("ix_deals_var_created", "deals", ["variation_id", "created_at"])
    op.create_index("ix_deals_alert_created", "deals", ["alert_status", "created_at"])
    op.create_index("ix_quotes_deal", "market_quotes", ["deal_id"])


def _copy_sqlite(bind) -> None:
    q = lambda sql: [dict(r) for r in bind.execute(sa.text(sql)).mappings()]  # noqa: E731
    meta = sa.MetaData()
    meta.reflect(bind, only=[f"{t}_v2" for t in NEW])
    t = {n: meta.tables[f"{n}_v2"] for n in NEW}

    seen: set[str] = set()
    products = []
    for c in q("SELECT * FROM product_classes ORDER BY id"):
        norm = _norm(c["name"]) or f"produto {c['id']}"
        if norm in seen:  # nomes iguais no legado: mantém os dois, sem mesclar sozinho
            log.warning("produto %s duplicado (%r): name_norm recebe sufixo", c["id"], c["name"])
            norm = f"{norm} #{c['id']}"
        seen.add(norm)
        products.append({"id": c["id"], "name": c["name"][:200], "name_norm": norm,
                         "created_at": c["created_at"], "updated_at": c["updated_at"]})
    if products:
        bind.execute(t["products"].insert(), products)

    rows = q("""SELECT l.*, v.class_id, v.name AS var_name, v.gtin
                FROM listings l JOIN variations v ON v.id = l.variation_id ORDER BY l.id""")
    orphans = q("SELECT count(*) AS n FROM variations v WHERE NOT EXISTS "
                "(SELECT 1 FROM listings l WHERE l.variation_id = v.id)")[0]["n"]
    if orphans:
        log.warning("%d variações sem link descartadas (no modelo v2 toda variação tem URL)", orphans)
    variations = [{
        "id": r["id"], "product_id": r["class_id"], "name": r["var_name"][:200],
        "gtin": (r["gtin"] or None) and str(r["gtin"])[:14],
        "store": ((urlparse(r["url"]).hostname or "").removeprefix("www.") or r["site"] or "?")[:120],
        "url": r["url"], "title": r["title"][:300],
        "image_url": r["image"], "target_price_cents": _cents(r["target_price"]) or None,
        "last_price_cents": _cents(r["last_price"]) or None,
        "last_status": "ok" if r["last_price"] else "never",
        "enabled": bool(r["enabled"]), "created_at": r["created_at"], "updated_at": r["updated_at"],
    } for r in rows]
    if variations:
        bind.execute(t["variations"].insert(), variations)

    hist = [{"id": h["id"], "variation_id": h["listing_id"], "price_cents": _cents(h["price"]),
             "seen_at": h["seen_at"]}
            for h in q("SELECT * FROM price_history ORDER BY id") if (h["price"] or 0) > 0]
    if hist:
        bind.execute(t["price_history"].insert(), hist)

    deals, quotes = [], []
    for d in q("SELECT * FROM deals ORDER BY id"):
        try:
            details = json.loads(d["details"] or "{}")
        except ValueError:
            details = {}
        reason = str(details.get("reason") or "")
        sent = bool(d["alerted"])
        deals.append({
            "id": d["id"], "variation_id": d["listing_id"], "buy_price_cents": _cents(d["buy_price"]),
            "reason_code": "target_price" if reason.startswith("abaixo do preço-alvo") else "below_normal",
            "reason": reason[:300] or "migrado do v1", "alert_status": "sent" if sent else "skipped",
            "alerted_at": d["created_at"] if sent else None, "created_at": d["created_at"],
        })
        for ch in details.get("channels") or []:
            quotes.append({
                "deal_id": d["id"], "channel": str(ch.get("channel"))[:40],
                "median_price_cents": _cents(ch.get("market_price")) or 0,
                "net_cents": _cents(ch.get("net")) or 0, "profit_cents": _cents(ch.get("profit")) or 0,
                "margin_bp": int(round(float(ch.get("margin") or 0) * 10000)),
                "samples": int(ch.get("samples") or 0),
            })
    if deals:
        bind.execute(t["deals"].insert(), deals)
    if quotes:
        bind.execute(t["market_quotes"].insert(), quotes)

    # Réplica é recriada vazia: o próximo sync precisa reenviar tudo.
    bind.execute(sa.text("DELETE FROM kv WHERE key LIKE 'sync_wm_%'"))
    log.info("catalog v2: %d produtos, %d variações, %d preços, %d deals, %d quotes",
             len(products), len(variations), len(hist), len(deals), len(quotes))


def upgrade() -> None:
    bind = op.get_bind()
    pg = bind.dialect.name == "postgresql"
    _create("_v2")
    if not pg:
        _copy_sqlite(bind)
    for name in OLD:
        op.drop_table(name)
    for name in NEW:
        op.rename_table(f"{name}_v2", name)
    _indexes()
    if pg:
        for name in NEW:
            op.execute(f"ALTER TABLE {name} ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    raise NotImplementedError("catalog v2 não tem downgrade: restaure o backup do SQLite (data/backups)")
