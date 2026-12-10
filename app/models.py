"""Modelos SQLAlchemy do catálogo (class → variation → listing → price_history)."""
from __future__ import annotations

from sqlalchemy import (
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class ProductClass(Base):
    __tablename__ = "product_classes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    updated_at: Mapped[str] = mapped_column(String, nullable=False)

    variations: Mapped[list[Variation]] = relationship(back_populates="product_class")


class Variation(Base):
    __tablename__ = "variations"
    __table_args__ = (UniqueConstraint("class_id", "name", name="uq_variation_class_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("product_classes.id"), nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    gtin: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    updated_at: Mapped[str] = mapped_column(String, nullable=False)

    product_class: Mapped[ProductClass] = relationship(back_populates="variations")
    listings: Mapped[list[Listing]] = relationship(back_populates="variation")


class Listing(Base):
    __tablename__ = "listings"
    __table_args__ = (
        Index("ix_list_var", "variation_id"),
        Index("ix_list_enabled", "enabled"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    variation_id: Mapped[int] = mapped_column(ForeignKey("variations.id"), nullable=False)
    site: Mapped[str] = mapped_column(String, nullable=False)
    url: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    title: Mapped[str] = mapped_column(String, nullable=False)
    image: Mapped[str | None] = mapped_column(String, nullable=True)
    target_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    enabled: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    updated_at: Mapped[str] = mapped_column(String, nullable=False)

    variation: Mapped[Variation] = relationship(back_populates="listings")
    prices: Mapped[list[PriceHistory]] = relationship(back_populates="listing")
    deals: Mapped[list[Deal]] = relationship(back_populates="listing")


class PriceHistory(Base):
    __tablename__ = "price_history"
    __table_args__ = (Index("ix_hist_listing", "listing_id", "seen_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("listings.id"), nullable=False)
    price: Mapped[float] = mapped_column(Float, nullable=False)
    seen_at: Mapped[str] = mapped_column(String, nullable=False)

    listing: Mapped[Listing] = relationship(back_populates="prices")


class Deal(Base):
    __tablename__ = "deals"
    __table_args__ = (Index("ix_deals_listing", "listing_id", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("listings.id"), nullable=False)
    variation_id: Mapped[int | None] = mapped_column(ForeignKey("variations.id"), nullable=True)
    buy_price: Mapped[float] = mapped_column(Float, nullable=False)
    best_channel: Mapped[str | None] = mapped_column(String, nullable=True)
    market_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    profit: Mapped[float | None] = mapped_column(Float, nullable=True)
    margin: Mapped[float | None] = mapped_column(Float, nullable=True)
    details: Mapped[str | None] = mapped_column(Text, nullable=True)
    alerted: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[str] = mapped_column(String, nullable=False)

    listing: Mapped[Listing] = relationship(back_populates="deals")


class Kv(Base):
    __tablename__ = "kv"

    key: Mapped[str] = mapped_column(String, primary_key=True)
    value: Mapped[str | None] = mapped_column(Text, nullable=True)
