import asyncio
import os

import pytest

from app import config, database as db
from app.mcp.server import mcp
from app.mcp.service import (
    list_catalog,
    register_listing,
    register_product_class,
    register_variation,
)


@pytest.fixture(autouse=True)
def _isolated_db(tmp_path):
    path = str(tmp_path / "mcp.db")
    old_path, old_url = config.DB_PATH, config.DATABASE_URL
    config.DB_PATH = path
    config.DATABASE_URL = ""
    os.environ["DB_PATH"] = path
    os.environ.pop("DATABASE_URL", None)
    db.get_engine(reset=True)
    yield
    config.DB_PATH = old_path
    config.DATABASE_URL = old_url
    db.get_engine(db.database_url(), reset=True)


@pytest.fixture(autouse=True)
def _public_dns(monkeypatch):
    """Listings de teste usam hosts fictícios; simula DNS público."""
    monkeypatch.setattr(
        "app.security.urls.socket.getaddrinfo",
        lambda host, port, *a, **k: [(None, None, None, None, ("93.184.216.34", port))],
    )


def test_register_and_list_catalog(monkeypatch):
    sync_calls: list[dict] = []

    def _fake_sync(*, ensure_remote_schema: bool = True):
        sync_calls.append({"ensure_remote_schema": ensure_remote_schema})
        return {"skipped": True, "reason": "test"}

    monkeypatch.setattr("app.sync.sync_to_supabase", _fake_sync)

    c = register_product_class("PlayStation 5")
    assert c["id"] and c["name"] == "PlayStation 5"
    v = register_variation(c["id"], "1TB", gtin="789")
    assert v["class_id"] == c["id"] and v["name"] == "1TB"
    l = register_listing(
        v["id"], "amazon", "https://amazon.example/ps5-1tb", "PS5 1TB Amazon",
        target_price=4000.0,
    )
    assert l["url"].endswith("ps5-1tb") and l["variation_id"] == v["id"]
    assert len(sync_calls) == 3  # class + variation + listing

    tree = list_catalog()
    assert tree["count_classes"] == 1
    assert tree["classes"][0]["variations"][0]["listings"][0]["site"] == "amazon"

    filtered = list_catalog(class_id=c["id"])
    assert filtered["count_classes"] == 1
    assert list_catalog(class_id=99999)["count_classes"] == 0


def test_register_rejects_bad_input():
    with pytest.raises(ValueError):
        register_product_class("  ")
    with pytest.raises(ValueError):
        register_variation(999, "x")
    c = register_product_class("X")
    v = register_variation(c["id"], "default")
    register_listing(v["id"], "loja", "https://loja/a", "A")
    with pytest.raises(ValueError, match="já existe"):
        register_listing(v["id"], "loja", "https://loja/a", "A de novo")


def test_mcp_tools_registered():
    tools = asyncio.run(mcp.list_tools())
    names = {t.name for t in tools}
    expected = {
        "register_product_class",
        "register_variation",
        "register_listing",
        "list_catalog",
        "list_deals",
        "get_listing_history",
        "run_hunt_once",
        "test_telegram",
    }
    assert names == expected


def test_ops_deals_history_and_hunt_guard(monkeypatch):
    from app.mcp import ops

    c = register_product_class("Cam")
    v = register_variation(c["id"], "default")
    l = register_listing(v["id"], "loja", "https://loja/cam", "Cam X", target_price=10)
    with db.connect() as session:
        db.add_price(session, l["id"], 9)
        db.insert_deal(session, l["id"], v["id"], 9, None, None, None, None, "{}", 1)

    deals = ops.list_deals(only_good=True, limit=10)
    assert deals["count"] >= 1
    hist = ops.get_listing_history(l["id"])
    assert hist["count"] == 1 and hist["history"][0]["price"] == 9

    monkeypatch.setattr(config, "MCP_ALLOW_HUNT", False)
    with pytest.raises(PermissionError):
        ops.run_hunt_once(confirm=True)
    monkeypatch.setattr(config, "MCP_ALLOW_HUNT", True)
    with pytest.raises(ValueError, match="confirm"):
        ops.run_hunt_once(confirm=False)
    monkeypatch.setattr("app.scraping.run_cycle", lambda: {"scraped": 0})
    assert ops.run_hunt_once(confirm=True)["ok"] is True
