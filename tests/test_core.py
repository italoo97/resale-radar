import os
import tempfile

import pytest
from sqlalchemy import create_engine, select, text

os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "t.db")
os.environ.pop("DATABASE_URL", None)

from app import config, database as db  # noqa: E402

# .env pode ter setdefault'ado DATABASE_URL no import — testes ficam em SQLite.
config.DATABASE_URL = ""
os.environ.pop("DATABASE_URL", None)

from app.core.matching import same_product, score  # noqa: E402
from app.core.pricing import evaluate_channel, is_below_normal, parse_brl, worth_it  # noqa: E402
from app.database.models import Deal, Listing as ListingModel  # noqa: E402
from app.marketplaces.base import Listing, Marketplace  # noqa: E402
from app.scraping import engines  # noqa: E402
from app.scraping.scraper import Scraped, parse_jsonld_blocks  # noqa: E402


@pytest.mark.parametrize("raw,exp", [
    ("R$ 1.299,90", 1299.9), ("R$ 89,00", 89.0), ("1299.90", 1299.9),
    ("1.299", 1299.0), ("R$\xa02.500", 2500.0), (49.9, 49.9), ("", None), (None, None)])
def test_parse_brl(raw, exp):
    assert parse_brl(raw) == exp


def test_below_normal():
    assert is_below_normal(80, [100, 100, 100], 0.2, 3)[0]
    assert not is_below_normal(85, [100, 100, 100], 0.2, 3)[0]
    assert not is_below_normal(10, [100], 0.2, 3)[0]
    assert is_below_normal(1400, [], 0.2, 3, target_price=1500)[0]


def test_channel_margin():
    r = evaluate_channel("ML", 100, [200, 210, 190], fee_pct=0.14, fixed_fee=6, shipping=0)
    assert r.market_price == 200 and r.net == 166 and r.profit == 66
    assert worth_it(r, 0.15, 20)
    assert not worth_it(evaluate_channel("ML", 160, [200], 0.14, 6, 0), 0.15, 20)


def test_matching():
    a = "Apple iPhone 15 128GB Preto"
    assert score(a, "iPhone 15 128 GB Apple preto lacrado") >= 80
    assert score(a, "Capinha iPhone 15 128GB") == 0
    assert score(a, "Apple iPhone 15 256GB Preto") == 0
    assert same_product("x", "07891234567890", "y", "7891234567890", 80)


def test_jsonld():
    blocks = ['{"@context":"https://schema.org","@graph":[{"@type":"Product","name":"Fone X",'
              '"gtin13":"7891234567890","image":["a.jpg"],"offers":{"@type":"Offer","price":"199.90",'
              '"availability":"https://schema.org/InStock"}}]}', "lixo{"]
    p = parse_jsonld_blocks(blocks)
    assert p == {"title": "Fone X", "price": 199.9, "gtin": "7891234567890", "image": "a.jpg", "available": True}


def test_catalog_schema_hierarchy():
    with db.connect() as session:
        db.init(session)
        cid = db.create_product_class(session, "PlayStation 5")
        v1 = db.create_variation(session, cid, "800GB", gtin="7891")
        v2 = db.create_variation(session, cid, "1TB")
        l1 = db.create_listing(session, v1, "amazon", "https://amazon/ps5-800", "PS5 800GB Amazon",
                               target_price=3500)
        l2 = db.create_listing(session, v1, "extra", "https://extra/ps5-800", "PS5 800GB Extra")
        db.create_listing(session, v2, "ml", "https://ml/ps5-1tb", "PS5 1TB ML")
        db.add_price(session, l1, 3600)
        db.add_price(session, l1, 3400)
        assert db.history_prices(session, l1, 30) == [3600, 3400]
        assert db.history_prices(session, l2, 30) == []
        ctx = db.listing_context(session, l1)
        assert ctx["class_name"] == "PlayStation 5"
        assert ctx["variation_name"] == "800GB"
        assert ctx["gtin"] == "7891"
        assert len(session.scalars(select(ListingModel).where(ListingModel.variation_id == v1)).all()) == 2


def test_migrate_legacy_products():
    path = os.path.join(tempfile.mkdtemp(), "legacy.db")
    eng = create_engine(f"sqlite:///{path}")
    with eng.begin() as raw:
        raw.execute(text(
            """CREATE TABLE products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                site TEXT NOT NULL, url TEXT NOT NULL UNIQUE, title TEXT NOT NULL,
                gtin TEXT, image TEXT, target_price REAL, last_price REAL,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            )"""
        ))
        raw.execute(text("CREATE TABLE kv (key TEXT PRIMARY KEY, value TEXT)"))
        raw.execute(text(
            """INSERT INTO products(site,url,title,gtin,image,target_price,last_price,created_at,updated_at)
               VALUES('loja','https://loja/z','Item Z','123',NULL,100,90,
                      '2020-01-01T00:00:00+00:00','2020-01-02T00:00:00+00:00')"""
        ))
    eng.dispose()

    old_path, old_url = config.DB_PATH, config.DATABASE_URL
    config.DB_PATH = path
    config.DATABASE_URL = ""
    db.get_engine(reset=True)
    try:
        with db.connect(path) as session:
            db.init(session)
            assert db.kv_get(session, "schema_catalog_v2") == "1"
            listing = db.get_listing_by_url(session, "https://loja/z")
            assert listing is not None
            assert listing.last_price == 90
            ctx = db.listing_context(session, listing.id)
            assert ctx["class_name"] == "Item Z" and ctx["variation_name"] == "default"
            db.init(session)
            assert len(session.scalars(select(ListingModel)).all()) == 1
    finally:
        config.DB_PATH = old_path
        config.DATABASE_URL = old_url
        db.get_engine(db.database_url(), reset=True)


class FakeMarket(Marketplace):
    name = "FakeML"
    fee_pct, fixed_fee = 0.14, 6

    def enabled(self):
        return True

    def search(self, query, limit=30):
        return [Listing(self.name, "Fone Bluetooth X Pro preto", p, "u") for p in (300, 310, 290)] + \
               [Listing(self.name, "Capa para Fone Bluetooth X Pro", 20, "u")]


def test_full_cycle(monkeypatch):
    sent = []
    monkeypatch.setattr(
        "app.scraping.compare.notifier.send",
        lambda t, **kwargs: sent.append(t) or True,
    )
    monkeypatch.setattr("app.scraping.cycle.all_marketplaces", lambda conn: [FakeMarket()])
    item = lambda p: Scraped("loja", "https://loja/x", "Fone Bluetooth X Pro Preto", p)  # noqa: E731

    for _ in range(3):
        assert engines.run_cycle(items=[item(250)])["candidates"] == 0
    s = engines.run_cycle(items=[item(150)])
    assert s["scraped"] == 1 and s["candidates"] == 1 and s["alerts"] == 1
    assert s["markets"] == ["FakeML"]
    assert s["sync"]["skipped"] is True
    assert "Lucro estimado" in sent[-1]
    assert engines.run_cycle(items=[item(150)])["alerts"] == 0
    assert engines.run_cycle(items=[item(140)])["alerts"] == 1

    with db.connect() as session:
        d = session.scalars(select(Deal).where(Deal.alerted == 1).order_by(Deal.id)).first()
        assert d.best_channel == "FakeML" and d.market_price == 300
        assert d.listing_id is not None


def test_drop_only_alert_is_deduped(monkeypatch):
    sent = []
    monkeypatch.setattr(
        "app.scraping.compare.notifier.send",
        lambda t, **kwargs: sent.append(t) or True,
    )
    monkeypatch.setattr("app.scraping.cycle.all_marketplaces", lambda conn: [])
    item = lambda p: Scraped("loja", "https://loja/y", "Air Fryer A&B <4L>", p, target_price=300)  # noqa: E731
    assert engines.run_cycle(items=[item(290)])["alerts"] == 1
    assert engines.run_cycle(items=[item(290)])["alerts"] == 0
    assert len(sent) == 1 and "A&amp;B &lt;4L&gt;" in sent[0]


def _with_fresh_db(fn):
    """Roda `fn` num SQLite isolado e restaura o engine do módulo."""
    path = os.path.join(tempfile.mkdtemp(), "iso.db")
    old_path, old_url = config.DB_PATH, config.DATABASE_URL
    config.DB_PATH = path
    config.DATABASE_URL = ""
    db.get_engine(reset=True)
    try:
        return fn()
    finally:
        config.DB_PATH = old_path
        config.DATABASE_URL = old_url
        db.get_engine(db.database_url(), reset=True)


def test_cycle_uses_active_listings_not_yaml(monkeypatch):
    """run_cycle() sem items lê listings enabled do DB e monta jobs jsonld."""
    captured = {}

    def fake_scrape(sites):
        captured["sites"] = sites
        return []

    monkeypatch.setattr("app.scraping.cycle.scrape_all", fake_scrape)
    monkeypatch.setattr("app.scraping.cycle.all_marketplaces", lambda conn: [])

    def body():
        with db.connect() as session:
            db.init(session)
            cid = db.create_product_class(session, "Headset")
            vid = db.create_variation(session, cid, "default")
            lid = db.create_listing(
                session, vid, "amazon", "https://amazon/hs-1", "Headset Pro", target_price=200,
            )
            db.create_listing(
                session, vid, "extra", "https://extra/hs-off", "Off", enabled=False,
            )
            session.commit()

        summary = engines.run_cycle()
        assert summary["scraped"] == 0 and summary["candidates"] == 0
        assert len(captured["sites"]) == 1
        job = captured["sites"][0]
        assert job["name"] == "amazon" and job["mode"] == "jsonld"
        assert job["urls"] == [{
            "url": "https://amazon/hs-1",
            "target_price": 200,
            "listing_id": lid,
            "variation_id": vid,
        }]

    _with_fresh_db(body)


def test_hunt_updates_price_history_for_registered_listing(monkeypatch):
    monkeypatch.setattr("app.scraping.compare.notifier.send", lambda t, **kwargs: True)
    monkeypatch.setattr("app.scraping.cycle.all_marketplaces", lambda conn: [])

    def body():
        with db.connect() as session:
            db.init(session)
            cid = db.create_product_class(session, "Console")
            vid = db.create_variation(session, cid, "1TB")
            lid = db.create_listing(
                session, vid, "loja", "https://loja/console-1tb", "Console 1TB", target_price=3500,
            )
            session.commit()

        item = lambda p: Scraped(  # noqa: E731
            "loja", "https://loja/console-1tb", "Console 1TB", p,
            listing_id=lid, variation_id=vid, target_price=3500,
        )
        for price in (4000, 3900, 3800):
            assert engines.run_cycle(items=[item(price)])["candidates"] == 0
        drop = engines.run_cycle(items=[item(3000)])
        assert drop["candidates"] == 1 and drop["alerts"] == 1

        with db.connect() as session:
            listing = session.get(ListingModel, lid)
            assert listing is not None and listing.last_price == 3000
            assert db.history_prices(session, lid, 30) == [4000, 3900, 3800, 3000]
            assert len(session.scalars(select(ListingModel)).all()) == 1
            deal = session.scalars(select(Deal).where(Deal.listing_id == lid)).first()
            assert deal is not None and deal.variation_id == vid

    _with_fresh_db(body)


def test_api():
    from fastapi.testclient import TestClient
    from app.api import app
    config.PORTAL_TOKEN = "s3"
    c = TestClient(app)
    assert c.get("/api/stats").status_code == 401
    r = c.get("/api/deals", headers={"X-Token": "s3"})
    assert r.status_code == 200 and isinstance(r.json(), list)
    stats = c.get("/api/stats", headers={"X-Token": "s3"}).json()
    assert "classes" in stats and "variations" in stats
    assert c.get("/").status_code == 200
