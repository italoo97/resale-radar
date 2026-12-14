"""fila de verificação: variations.next_check_at

Revision ID: 20261214_0005
Revises: 20261211_0004
Create Date: 2026-12-14

NULL = nunca verificada (vai na frente da fila). Roda também no Postgres, porque
`variations` é sincronizada com a réplica.
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261214_0005"
down_revision: Union[str, Sequence[str], None] = "20261211_0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TS = sa.String().with_variant(sa.TIMESTAMP(timezone=True), "postgresql")


def upgrade() -> None:
    with op.batch_alter_table("variations") as b:
        b.add_column(sa.Column("next_check_at", TS, nullable=True))
    op.create_index("ix_var_due", "variations", ["next_check_at"])


def downgrade() -> None:
    op.drop_index("ix_var_due", table_name="variations")
    with op.batch_alter_table("variations") as b:
        b.drop_column("next_check_at")
