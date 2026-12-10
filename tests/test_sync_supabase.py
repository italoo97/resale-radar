"""Sync SQLite local → remoto (segundo SQLite simula Supabase)."""
from __future__ import annotations

import os
import tempfile

import pytest
from sqlalchemy import create_engine, func, select

os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "local.db")
os.environ.pop("DATABASE_URL", None)

from app import config, database as db  # noqa: E402
from app.database.models import Base, Deal, Listing, PriceHistory, ProductClass, Variation  # noqa: E402
from app.sync import sync_to_supabase  # noqa: E402
from app.sync.export import export_catalog  # noqa: E402
from app.sync.upsert import upsert_payload  # noqa: E402

config.DATABASE_URL = ""
os.environ.pop("DATABASE_URL", None)


@pytest.fixture()
def local_db(tmp_path):
    path = str(tmp_path / "local.db")
    old_path, old_url = config.DB_PATH, config.DATABASE_URL
    config.DB_PATH = path
    config.DATABASE_URL = ""
    os.environ["DB_PATH"] = path
    os.environ.pop("DATABASE_URL", None)
    db.get_engine(reset=True)
    db.get_remote_engine(reset=True)
    with db.connect() as session:
        db.init(session)
    yield path
    config.DB_PATH = old_path
    config.DATABASE_URL = old_url
    db.get_engine(reset=True)
    db.get_remote_engine(reset=True)


def test_sync_skipped_without_database_url(local_db):
    assert sync_to_supabase() == {"skipped": True, "reason": "DATABASE_URL vazio"}


def test_export_and_upsert_to_second_sqlite(local_db, tmp_path):
    with db.connect() as session:
        cid = db.create_product_class(session, "PS5")
        vid = db.create_variation(session, cid, "1TB", gtin="789")
        lid = db.create_listing(session, vid, "amazon", "https://amazon/ps5", "PS5 1TB", target_price=4000)
        db.add_price(session, lid, 3900)
        db.add_price(session, lid, 3500)
        db.insert_deal(session, lid, vid, 3500, "FakeML", 4200, 500, 0.2, "{}", 1)
        db.kv_set(session, "ml_token", "secret-should-not-sync")
        payload = export_catalog(session)

    assert len(payload["product_classes"]) == 1
    assert len(payload["price_history"]) == 2
    assert len(payload["deals"]) == 1
    assert "kv" not in payload

    remote_path = str(tmp_path / "remote.db")
    eng = create_engine(f"sqlite:///{remote_path}", future=True)
    Base.metadata.create_all(eng)
    from sqlalchemy.orm import sessionmaker

    Remote = sessionmaker(bind=eng, future=True, autoflush=False, autocommit=False)
    remote = Remote()
    try:
        counts = upsert_payload(remote, payload)
        remote.commit()
        assert counts["product_classes"] == 1
        assert counts["listings"] == 1
        assert counts["price_history"] == 2
        assert counts["deals"] == 1
        assert remote.scalar(select(func.count()).select_from(ProductClass)) == 1
        assert remote.scalar(select(func.count()).select_from(Variation)) == 1
        assert remote.scalar(select(Listing).where(Listing.url == "https://amazon/ps5")).url.endswith("ps5")
        assert remote.scalar(select(func.count()).select_from(PriceHistory)) == 2
        assert remote.scalar(select(Deal).where(Deal.listing_id == lid)).variation_id == vid
        # idempotente
        counts2 = upsert_payload(remote, payload)
        remote.commit()
        assert counts2["listings"] == 1
        assert remote.scalar(select(func.count()).select_from(PriceHistory)) == 2
    finally:
        remote.close()
        eng.dispose()


def test_sync_to_supabase_with_sqlite_remote(local_db, tmp_path, monkeypatch):
    remote_path = str(tmp_path / "remote.db")
    remote_url = f"sqlite:///{remote_path}"
    monkeypatch.setattr(config, "DATABASE_URL", remote_url)
    # normalize leave sqlite alone
    monkeypatch.setattr(
        "app.database.session.remote_database_url",
        lambda: remote_url,
    )
    db.get_remote_engine(reset=True)

    with db.connect() as session:
        cid = db.create_product_class(session, "Headset")
        vid = db.create_variation(session, cid, "default")
        lid = db.create_listing(session, vid, "loja", "https://loja/hs", "HS")
        db.add_price(session, lid, 100)

    # ensure_remote_schema via alembic on sqlite remote
    summary = sync_to_supabase(ensure_remote_schema=True)
    assert summary["skipped"] is False
    assert summary["counts"]["listings"] == 1
    assert summary["counts"]["price_history"] == 1

    eng = create_engine(remote_url, future=True)
    from sqlalchemy.orm import Session

    with Session(eng) as s:
        assert s.scalar(select(func.count()).select_from(Listing)) == 1
        assert s.scalar(select(func.count()).select_from(PriceHistory)) == 1
    eng.dispose()


def _patch_remote(monkeypatch, remote_url: str):
    monkeypatch.setattr(config, "DATABASE_URL", remote_url)
    monkeypatch.setattr(
        "app.database.session.remote_database_url",
        lambda: remote_url,
    )
    db.get_remote_engine(reset=True)


def test_sync_batches_all_price_history(local_db, tmp_path, monkeypatch):
    remote_url = f"sqlite:///{tmp_path / 'remote.db'}"
    _patch_remote(monkeypatch, remote_url)
    monkeypatch.setattr("app.sync.upsert.BATCH_SIZE", 2)

    with db.connect() as session:
        cid = db.create_product_class(session, "Batch")
        vid = db.create_variation(session, cid, "default")
        lid = db.create_listing(session, vid, "loja", "https://loja/batch", "B")
        for price in (10, 20, 30, 40, 50):
            db.add_price(session, lid, price)

    summary = sync_to_supabase(ensure_remote_schema=True)
    assert summary["counts"]["price_history"] == 5

    eng = create_engine(remote_url, future=True)
    from sqlalchemy.orm import Session

    with Session(eng) as s:
        assert s.scalar(select(func.count()).select_from(PriceHistory)) == 5
    eng.dispose()


def test_second_sync_skips_already_sent_history(local_db, tmp_path, monkeypatch):
    remote_url = f"sqlite:///{tmp_path / 'remote.db'}"
    _patch_remote(monkeypatch, remote_url)

    with db.connect() as session:
        cid = db.create_product_class(session, "WM")
        vid = db.create_variation(session, cid, "default")
        lid = db.create_listing(session, vid, "loja", "https://loja/wm", "W")
        db.add_price(session, lid, 11)
        db.add_price(session, lid, 12)

    first = sync_to_supabase(ensure_remote_schema=True)
    assert first["counts"]["price_history"] == 2

    second = sync_to_supabase(ensure_remote_schema=False)
    assert second["counts"]["price_history"] == 0
    assert second["counts"]["listings"] == 1

    with db.connect() as session:
        db.add_price(session, int(lid), 13)

    third = sync_to_supabase(ensure_remote_schema=False)
    assert third["counts"]["price_history"] == 1

    eng = create_engine(remote_url, future=True)
    from sqlalchemy.orm import Session

    with Session(eng) as s:
        assert s.scalar(select(func.count()).select_from(PriceHistory)) == 3
    eng.dispose()
