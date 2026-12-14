"""MCP v2: cadastro idempotente, erros com código, saída estruturada e formatos."""
import asyncio
import json
import os

import pytest
from mcp import Client
from mcp.server.mcpserver.exceptions import ToolError

from app import config, database as db
from app.core.pricing import PriceAssessment
from app.mcp import ops
from app.mcp.contract import to_toon
from app.mcp.server import mcp
from app.mcp.service import (
    list_catalog,
    register_product,
    register_variation,
    search_catalog,
    update_variation,
)


@pytest.fixture(autouse=True)
def _isolated_db(tmp_path, monkeypatch):
    path = str(tmp_path / "mcp.db")
    old_path, old_url = config.DB_PATH, config.DATABASE_URL
    config.DB_PATH = path
    config.DATABASE_URL = ""
    os.environ["DB_PATH"] = path
    os.environ.pop("DATABASE_URL", None)
    db.get_engine(reset=True)
    monkeypatch.setattr("app.mcp.service._sync_in_background", lambda: None)
    yield
    config.DB_PATH = old_path
    config.DATABASE_URL = old_url
    db.get_engine(db.database_url(), reset=True)


@pytest.fixture(autouse=True)
def _public_dns(monkeypatch):
    """Hosts de teste são fictícios; simula DNS público."""
    monkeypatch.setattr(
        "app.security.urls.socket.getaddrinfo",
        lambda host, port, *a, **k: [(None, None, None, None, ("93.184.216.34", port))],
    )


def _code(exc: pytest.ExceptionInfo) -> str:
    return json.loads(str(exc.value))["code"]


def test_register_is_idempotent_and_searchable():
    p = register_product("PlayStation 5")
    assert p["created"] and register_product("playstation  5")["id"] == p["id"]
    v = register_variation(p["id"], "1TB", "https://www.amazon.com.br/ps5", gtin="7891000100103",
                           target_price=4000)
    assert v["created"] and v["store"] == "amazon.com.br" and v["target_price"] == 4000
    again = register_variation(p["id"], "1TB", "https://www.amazon.com.br/ps5")
    assert again["id"] == v["id"] and not again["created"]

    assert search_catalog(q="playstation")["items"][0]["id"] == v["id"]
    assert search_catalog(gtin="7891000100103")["items"][0]["id"] == v["id"]
    assert search_catalog(store="www.amazon.com.br")["items"][0]["id"] == v["id"]
    tree = list_catalog()
    assert tree["items"][0]["variations"][0]["store"] == "amazon.com.br"


def test_update_and_archive_variation():
    p = register_product("Cam")
    v = register_variation(p["id"], "default", "https://loja.com/cam", target_price=10)
    assert update_variation(v["id"], target_price=8)["target_price"] == 8
    assert update_variation(v["id"], clear_target_price=True)["target_price"] is None
    assert update_variation(v["id"], archived=True)["archived"] is True
    assert search_catalog()["items"] == []
    assert len(search_catalog(include_archived=True)["items"]) == 1


def test_errors_have_codes_the_model_can_act_on():
    with pytest.raises(ToolError) as e:
        register_product("  ")
    assert _code(e) == "invalid_argument"
    with pytest.raises(ToolError) as e:
        register_variation(999, "x", "https://loja.com/x")
    assert _code(e) == "not_found" and "register_product" in json.loads(str(e.value))["hint"]
    p = register_product("X")
    with pytest.raises(ToolError) as e:
        register_variation(p["id"], "x", "file:///etc/passwd")
    assert _code(e) == "invalid_argument"
    with pytest.raises(ToolError) as e:
        register_variation(p["id"], "x", "https://loja.com/x", gtin="123")
    assert _code(e) == "invalid_argument"
    other = register_product("Y")
    register_variation(p["id"], "x", "https://loja.com/dup")
    with pytest.raises(ToolError) as e:
        register_variation(other["id"], "x", "https://loja.com/dup")
    assert _code(e) == "duplicate"


def test_pagination_cursor():
    p = register_product("Pag")
    for i in range(5):
        register_variation(p["id"], f"v{i}", f"https://loja.com/p{i}")
    first = search_catalog(limit=2)
    assert len(first["items"]) == 2 and first["next_cursor"]
    second = search_catalog(limit=2, cursor=first["next_cursor"])
    assert second["items"][0]["id"] > first["items"][-1]["id"]


def test_price_history_analysis_flags_fake_promo():
    p = register_product("TV")
    v = register_variation(p["id"], "50pol", "https://loja.com/tv")
    with db.connect() as session:
        for price in (100, 100, 100, 100, 150, 105):
            db.add_price(session, v["id"], price)
    out = ops.get_price_history(v["id"])
    assert out["analysis"]["verdict"] == "fake_promo"
    assert out["analysis"]["normal_price"] == 100 and out["items"][0]["price"] == 105
    with pytest.raises(ToolError) as e:
        ops.get_price_history(9999)
    assert _code(e) == "not_found"


def test_hunt_guard(monkeypatch):
    monkeypatch.setattr(config, "MCP_ALLOW_HUNT", False)
    with pytest.raises(ToolError) as e:
        ops.run_hunt_once(confirm=True)
    assert _code(e) == "forbidden"
    monkeypatch.setattr(config, "MCP_ALLOW_HUNT", True)
    with pytest.raises(ToolError) as e:
        ops.run_hunt_once(confirm=False)
    assert _code(e) == "confirm_required"
    monkeypatch.setattr("app.scraping.run_cycle_isolated", lambda: {"scraped": 0})
    assert ops.run_hunt_once(confirm=True)["ok"] is True


def test_every_tool_has_schema_title_and_annotations():
    tools = asyncio.run(mcp.list_tools())
    assert {t.name for t in tools} == {
        "register_product", "register_variation", "update_variation", "search_catalog",
        "list_catalog", "list_deals", "get_price_history", "run_hunt_once", "test_telegram",
        "bulk_register_variations", "get_queue_status",
    }
    for t in tools:
        assert t.output_schema, t.name
        assert t.title and t.annotations, t.name


def test_end_to_end_client_sees_error_code_and_toon():
    """Cliente MCP real (in-process): erro vem como isError com JSON; format=toon muda só o texto."""
    p = register_product("Fone")
    v = register_variation(p["id"], "Preto", "https://loja.com/fone")
    with db.connect() as session:
        db.add_price(session, v["id"], 99.9)
        a = PriceAssessment(True, "target_price", "abaixo do alvo", None, None, None, False)
        db.insert_deal(session, v["id"], 99.9, a, [], alert=True)

    async def run():
        async with Client(mcp) as c:
            err = await c.call_tool("register_variation", {"product_id": 999, "name": "x",
                                                            "url": "https://loja.com/x"})
            ok = await c.call_tool("list_deals", {"only_sent": False, "format": "toon"})
            return err, ok

    err, ok = asyncio.run(run())
    assert err.is_error and '"code": "not_found"' in err.content[0].text
    assert not ok.is_error
    assert ok.structured_content["items"][0]["buy_price"] == 99.9
    assert ok.content[0].text.startswith("next_cursor: null\nitems[1]{")


def test_toon_quotes_ambiguous_strings():
    out = to_toon({"items": [{"a": "x,y", "b": "true", "c": None, "d": 1.5}]}, "items")
    assert out == 'items[1]{a,b,c,d}:\n  "x,y","true",null,1.5'


def test_bulk_register_reports_each_item_and_queues_new_ones():
    from app.mcp.service import bulk_register_variations, get_queue_status

    items = [
        {"product": "Air Fryer", "name": "4L", "url": "https://loja.com/af4", "target_price": 300},
        {"product": "air  fryer", "name": "5L", "url": "https://loja.com/af5"},   # mesmo produto
        {"product": "Air Fryer", "name": "4L", "url": "https://loja.com/af4"},    # repetido
        {"product": "TV", "name": "x", "url": "file:///etc/passwd"},              # inválido
        {"product": "", "name": "x", "url": "https://loja.com/y"},                # sem produto
    ]
    out = bulk_register_variations(items)
    assert (out["created"], out["existing"], out["failed"]) == (2, 1, 2)
    assert out["results"][0]["product_id"] == out["results"][1]["product_id"]
    assert out["results"][2]["created"] is False
    assert [r["error"]["code"] for r in out["results"] if not r["ok"]] == ["invalid_argument"] * 2
    q = get_queue_status()
    assert q["active"] == 2 and q["never_checked"] == 2 and q["due_now"] == 2
    with pytest.raises(ToolError) as e:
        bulk_register_variations([items[0]] * 51)
    assert _code(e) == "invalid_argument"
