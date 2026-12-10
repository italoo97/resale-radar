"""catalog baseline: class → variation → listing → price_history

Revision ID: 20261210_0001
Revises:
Create Date: 2026-12-10

"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261210_0001"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _tables() -> set[str]:
    return set(sa.inspect(op.get_bind()).get_table_names())


def upgrade() -> None:
    tables = _tables()
    if "product_classes" not in tables:
        op.create_table(
            "product_classes",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("name", sa.String(), nullable=False),
            sa.Column("created_at", sa.String(), nullable=False),
            sa.Column("updated_at", sa.String(), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
    if "kv" not in tables:
        op.create_table(
            "kv",
            sa.Column("key", sa.String(), nullable=False),
            sa.Column("value", sa.Text(), nullable=True),
            sa.PrimaryKeyConstraint("key"),
        )
    tables = _tables()
    if "variations" not in tables:
        op.create_table(
            "variations",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("class_id", sa.Integer(), nullable=False),
            sa.Column("name", sa.String(), nullable=False),
            sa.Column("gtin", sa.String(), nullable=True),
            sa.Column("created_at", sa.String(), nullable=False),
            sa.Column("updated_at", sa.String(), nullable=False),
            sa.ForeignKeyConstraint(["class_id"], ["product_classes.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("class_id", "name", name="uq_variation_class_name"),
        )
        op.create_index("ix_var_class", "variations", ["class_id"])
    if "listings" not in tables:
        op.create_table(
            "listings",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("variation_id", sa.Integer(), nullable=False),
            sa.Column("site", sa.String(), nullable=False),
            sa.Column("url", sa.String(), nullable=False),
            sa.Column("title", sa.String(), nullable=False),
            sa.Column("image", sa.String(), nullable=True),
            sa.Column("target_price", sa.Float(), nullable=True),
            sa.Column("last_price", sa.Float(), nullable=True),
            sa.Column("enabled", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("created_at", sa.String(), nullable=False),
            sa.Column("updated_at", sa.String(), nullable=False),
            sa.ForeignKeyConstraint(["variation_id"], ["variations.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("url"),
        )
        op.create_index("ix_list_var", "listings", ["variation_id"])
        op.create_index("ix_list_enabled", "listings", ["enabled"])
    if "price_history" not in tables:
        op.create_table(
            "price_history",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("listing_id", sa.Integer(), nullable=False),
            sa.Column("price", sa.Float(), nullable=False),
            sa.Column("seen_at", sa.String(), nullable=False),
            sa.ForeignKeyConstraint(["listing_id"], ["listings.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_hist_listing", "price_history", ["listing_id", "seen_at"])
    if "deals" not in tables:
        op.create_table(
            "deals",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("listing_id", sa.Integer(), nullable=False),
            sa.Column("variation_id", sa.Integer(), nullable=True),
            sa.Column("buy_price", sa.Float(), nullable=False),
            sa.Column("best_channel", sa.String(), nullable=True),
            sa.Column("market_price", sa.Float(), nullable=True),
            sa.Column("profit", sa.Float(), nullable=True),
            sa.Column("margin", sa.Float(), nullable=True),
            sa.Column("details", sa.Text(), nullable=True),
            sa.Column("alerted", sa.Integer(), server_default="0"),
            sa.Column("created_at", sa.String(), nullable=False),
            sa.ForeignKeyConstraint(["listing_id"], ["listings.id"]),
            sa.ForeignKeyConstraint(["variation_id"], ["variations.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_deals_listing", "deals", ["listing_id", "created_at"])


def downgrade() -> None:
    tables = _tables()
    if "deals" in tables:
        op.drop_index("ix_deals_listing", table_name="deals")
        op.drop_table("deals")
    if "price_history" in tables:
        op.drop_index("ix_hist_listing", table_name="price_history")
        op.drop_table("price_history")
    if "listings" in tables:
        op.drop_index("ix_list_enabled", table_name="listings")
        op.drop_index("ix_list_var", table_name="listings")
        op.drop_table("listings")
    if "variations" in tables:
        op.drop_index("ix_var_class", table_name="variations")
        op.drop_table("variations")
    if "kv" in tables:
        op.drop_table("kv")
    if "product_classes" in tables:
        op.drop_table("product_classes")
