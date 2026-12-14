"""Modelos do catálogo: produto → variação (loja + link + último preço) → histórico.

Convenções (SDD-001 §4.1):
- dinheiro em centavos (`*_cents`, INTEGER); a borda (API/MCP) fala em reais;
- datas ISO-8601 UTC; no Postgres viram `timestamptz` (ver `UTCDateTime`);
- nada é apagado: `archived_at` marca o que saiu do monitoramento.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    TypeDecorator,
)
from sqlalchemy.dialects.postgresql import TIMESTAMP
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class UTCDateTime(TypeDecorator):
    """Texto ISO-8601 UTC no app; `timestamptz` no Postgres, texto no SQLite."""

    impl = String
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(TIMESTAMP(timezone=True))
        return dialect.type_descriptor(String())

    def process_bind_param(self, value, dialect):
        if value is None or dialect.name != "postgresql" or isinstance(value, datetime):
            return value
        return datetime.fromisoformat(value.replace("Z", "+00:00"))

    def process_result_value(self, value, dialect):
        if isinstance(value, datetime):
            return value.isoformat(timespec="seconds")
        return value


class Base(DeclarativeBase):
    pass


LAST_STATUSES = ("never", "ok", "out_of_stock", "error")
REASON_CODES = ("target_price", "historic_low", "below_normal", "below_market")
ALERT_STATUSES = ("skipped", "pending", "sent", "failed")


def _in(col: str, values: tuple[str, ...]) -> str:
    return f"{col} IN ({', '.join(repr(v) for v in values)})"


class Product(Base):
    """Produto principal (ex.: "iPhone 15")."""

    __tablename__ = "products"
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    # lower + sem acento + espaços colapsados: impede "iPhone 15" e "iphone  15" duplicados.
    name_norm: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    archived_at: Mapped[str | None] = mapped_column(UTCDateTime, nullable=True)
    created_by: Mapped[str] = mapped_column(String(80), nullable=False, default="system")
    updated_by: Mapped[str] = mapped_column(String(80), nullable=False, default="system")
    created_at: Mapped[str] = mapped_column(UTCDateTime, nullable=False)
    updated_at: Mapped[str] = mapped_column(UTCDateTime, nullable=False)

    variations: Mapped[list[Variation]] = relationship(back_populates="product")


class Variation(Base):
    """Variação de um produto numa loja: o link monitorado e o último preço visto."""

    __tablename__ = "variations"
    __table_args__ = (
        CheckConstraint("target_price_cents IS NULL OR target_price_cents > 0", name="ck_var_target"),
        CheckConstraint("last_price_cents IS NULL OR last_price_cents > 0", name="ck_var_last"),
        CheckConstraint(_in("last_status", LAST_STATUSES), name="ck_var_status"),
        Index("ix_var_product", "product_id"),
        Index("ix_var_gtin", "gtin"),
        Index("ix_var_active", "enabled", "archived_at"),
        Index("ix_var_due", "next_check_at"),
        Index("ix_var_updated", "updated_at"),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="RESTRICT"), nullable=False,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)  # ex.: "128GB Preto"
    gtin: Mapped[str | None] = mapped_column(String(14), nullable=True)
    store: Mapped[str] = mapped_column(String(120), nullable=False)  # host da URL
    url: Mapped[str] = mapped_column(String(2048), nullable=False, unique=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    image_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    target_price_cents: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_price_cents: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_seen_at: Mapped[str | None] = mapped_column(UTCDateTime, nullable=True)
    # Fila de verificação: NULL = nunca verificada (vai na frente); senão, quando checar de novo.
    next_check_at: Mapped[str | None] = mapped_column(UTCDateTime, nullable=True)
    last_status: Mapped[str] = mapped_column(String(20), nullable=False, default="never")
    consecutive_failures: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    archived_at: Mapped[str | None] = mapped_column(UTCDateTime, nullable=True)
    created_by: Mapped[str] = mapped_column(String(80), nullable=False, default="system")
    updated_by: Mapped[str] = mapped_column(String(80), nullable=False, default="system")
    created_at: Mapped[str] = mapped_column(UTCDateTime, nullable=False)
    updated_at: Mapped[str] = mapped_column(UTCDateTime, nullable=False)

    product: Mapped[Product] = relationship(back_populates="variations")
    prices: Mapped[list[PriceHistory]] = relationship(back_populates="variation")
    deals: Mapped[list[Deal]] = relationship(back_populates="variation")


class PriceHistory(Base):
    """Cada coleta de preço de uma variação."""

    __tablename__ = "price_history"
    __table_args__ = (
        CheckConstraint("price_cents > 0", name="ck_hist_price"),
        Index("ix_hist_var_seen", "variation_id", "seen_at"),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    variation_id: Mapped[int] = mapped_column(
        ForeignKey("variations.id", ondelete="RESTRICT"), nullable=False,
    )
    price_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    in_stock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    seen_at: Mapped[str] = mapped_column(UTCDateTime, nullable=False)

    variation: Mapped[Variation] = relationship(back_populates="prices")


class Deal(Base):
    """Oportunidade detectada (Motor 1) com a referência usada na decisão."""

    __tablename__ = "deals"
    __table_args__ = (
        CheckConstraint(_in("reason_code", REASON_CODES), name="ck_deal_reason"),
        CheckConstraint(_in("alert_status", ALERT_STATUSES), name="ck_deal_alert"),
        Index("ix_deals_var_created", "variation_id", "created_at"),
        Index("ix_deals_alert_created", "alert_status", "created_at"),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    variation_id: Mapped[int] = mapped_column(
        ForeignKey("variations.id", ondelete="RESTRICT"), nullable=False,
    )
    buy_price_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    reason_code: Mapped[str] = mapped_column(String(20), nullable=False)
    reason: Mapped[str] = mapped_column(String(300), nullable=False)
    normal_price_cents: Mapped[int | None] = mapped_column(Integer, nullable=True)  # mediana da janela
    min_price_cents: Mapped[int | None] = mapped_column(Integer, nullable=True)     # mínima da janela
    market_price_cents: Mapped[int | None] = mapped_column(Integer, nullable=True)  # mediana em outras lojas
    alert_status: Mapped[str] = mapped_column(String(10), nullable=False, default="pending")
    alerted_at: Mapped[str | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[str] = mapped_column(UTCDateTime, nullable=False)

    variation: Mapped[Variation] = relationship(back_populates="deals")
    quotes: Mapped[list[MarketQuote]] = relationship(
        back_populates="deal", order_by="MarketQuote.profit_cents.desc()",
    )


class MarketQuote(Base):
    """Resultado do Motor 2 por canal de revenda (substitui o JSON `deals.details`)."""

    __tablename__ = "market_quotes"
    __table_args__ = (
        Index("ix_quotes_deal", "deal_id"),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    deal_id: Mapped[int] = mapped_column(ForeignKey("deals.id", ondelete="RESTRICT"), nullable=False)
    channel: Mapped[str] = mapped_column(String(40), nullable=False)  # nome do marketplace
    median_price_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    net_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    profit_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    margin_bp: Mapped[int] = mapped_column(Integer, nullable=False)  # 1550 = 15,50%
    samples: Mapped[int] = mapped_column(Integer, nullable=False)
    best_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)

    deal: Mapped[Deal] = relationship(back_populates="quotes")


class Kv(Base):
    """Estado operacional local (token do ML, watermarks do sync). Nunca sincronizado."""

    __tablename__ = "kv"

    key: Mapped[str] = mapped_column(String, primary_key=True)
    value: Mapped[str | None] = mapped_column(Text, nullable=True)


class McpOAuthClient(Base):
    """Cliente OAuth do MCP registrado por DCR (ex.: cada conexão do Grok). Nunca sincronizado."""

    __tablename__ = "mcp_oauth_clients"

    client_id: Mapped[str] = mapped_column(String(200), primary_key=True)
    client_info: Mapped[str] = mapped_column(Text, nullable=False)  # JSON do RFC 7591
    created_at: Mapped[str] = mapped_column(UTCDateTime, nullable=False)
    last_used_at: Mapped[str | None] = mapped_column(UTCDateTime, nullable=True)


class McpOAuthToken(Base):
    """Token OAuth emitido pelo MCP. Só o SHA-256 fica no banco; o valor em claro nunca."""

    __tablename__ = "mcp_oauth_tokens"
    __table_args__ = (
        CheckConstraint("kind IN ('access', 'refresh')", name="ck_tok_kind"),
        Index("ix_tok_grant", "grant_id"),
        Index("ix_tok_expires", "expires_at"),
    )

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    grant_id: Mapped[str] = mapped_column(String(32), nullable=False)  # mesma autorização (access + refresh + rotações)
    client_id: Mapped[str] = mapped_column(String(200), nullable=False)
    scopes: Mapped[str] = mapped_column(String(200), nullable=False)
    resource: Mapped[str | None] = mapped_column(String(500), nullable=True)
    subject: Mapped[str | None] = mapped_column(String(80), nullable=True)
    expires_at: Mapped[int] = mapped_column(Integer, nullable=False)  # epoch, como o SDK
    revoked_at: Mapped[str | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[str] = mapped_column(UTCDateTime, nullable=False)


class AuditLog(Base):
    """Quem fez o quê: escritas do MCP, ciclos disparados e eventos de login. Nunca sincronizado."""

    __tablename__ = "audit_log"
    __table_args__ = (Index("ix_audit_at", "at"), Index("ix_audit_entity", "entity", "entity_id"),
                      {"sqlite_autoincrement": True})

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    at: Mapped[str] = mapped_column(UTCDateTime, nullable=False)
    actor: Mapped[str] = mapped_column(String(200), nullable=False)
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    entity: Mapped[str] = mapped_column(String(40), nullable=False)
    entity_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    changes: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON sem segredos
