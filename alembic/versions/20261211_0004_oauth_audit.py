"""OAuth do MCP persistido (só hash) + audit_log

Revision ID: 20261211_0004
Revises: 20261211_0003
Create Date: 2026-12-11

SDD-001 Fase 3. Tabelas só do runner (SQLite): no Postgres (réplica) a migração não faz
nada, porque essas tabelas nunca são sincronizadas.
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261211_0004"
down_revision: Union[str, Sequence[str], None] = "20261211_0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        return
    op.create_table(
        "mcp_oauth_clients",
        sa.Column("client_id", sa.String(200), primary_key=True),
        sa.Column("client_info", sa.Text(), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("last_used_at", sa.String(), nullable=True),
    )
    op.create_table(
        "mcp_oauth_tokens",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("grant_id", sa.String(32), nullable=False),
        sa.Column("client_id", sa.String(200), nullable=False),
        sa.Column("scopes", sa.String(200), nullable=False),
        sa.Column("resource", sa.String(500), nullable=True),
        sa.Column("subject", sa.String(80), nullable=True),
        sa.Column("expires_at", sa.Integer(), nullable=False),
        sa.Column("revoked_at", sa.String(), nullable=True),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.CheckConstraint("kind IN ('access', 'refresh')", name="ck_tok_kind"),
    )
    op.create_index("ix_tok_grant", "mcp_oauth_tokens", ["grant_id"])
    op.create_index("ix_tok_expires", "mcp_oauth_tokens", ["expires_at"])
    op.create_table(
        "audit_log",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("at", sa.String(), nullable=False),
        sa.Column("actor", sa.String(200), nullable=False),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("entity", sa.String(40), nullable=False),
        sa.Column("entity_id", sa.String(80), nullable=True),
        sa.Column("changes", sa.Text(), nullable=True),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_audit_at", "audit_log", ["at"])
    op.create_index("ix_audit_entity", "audit_log", ["entity", "entity_id"])


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        return
    op.drop_table("audit_log")
    op.drop_table("mcp_oauth_tokens")
    op.drop_table("mcp_oauth_clients")
