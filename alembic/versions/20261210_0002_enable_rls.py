"""Enable RLS on public tables (Postgres/Supabase only).

Revision ID: 20261210_0002
Revises: 20261210_0001
Create Date: 2026-12-10

Sem policies: anon/authenticated ficam sem acesso; service_role ignora RLS.
No-op em SQLite.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "20261210_0002"
down_revision: Union[str, Sequence[str], None] = "20261210_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_RLS_TABLES = (
    "product_classes",
    "variations",
    "listings",
    "price_history",
    "deals",
    "kv",
    "alembic_version",
)


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    for table in _RLS_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    for table in _RLS_TABLES:
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
