import os
import tempfile

import pytest
from sqlalchemy import select

os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "t.db")
os.environ.pop("DATABASE_URL", None)

from app import config, database as db  # noqa: E402

# .env pode ter setdefault'ado DATABASE_URL no import — testes ficam em SQLite.
config.DB_PATH = os.environ["DB_PATH"]
config.DATABASE_URL = ""
os.environ.pop("DATABASE_URL", None)
db.get_engine(reset=True)

from app.core.matching import same_product, score  # noqa: E402
from app.core.pricing import assess_price, evaluate_channel, parse_brl, worth_it  # noqa: E402
from app.database.models import Deal, Variation  # noqa: E402
from app.marketplaces.base import Listing, Marketplace  # noqa: E402
from app.scraping import run_cycle  # noqa: E402
from app.scraping.scraper import Scraped, parse_jsonld_blocks  # noqa: E402


@pytest.fixture(autouse=True)
def _isolate_core_db(tmp_path):
    """Cada teste do módulo em SQLite fresco (evita poluir data/ofertas.db)."""
    path = str(tmp_path / "core.db")
    old_path, old_url = config.DB_PATH, config.DATABASE_URL
    config.DB_PATH = path
    config.DATABASE_URL = ""
    os.environ["DB_PATH"] = path
    os.environ.pop("DATABASE_URL", None)
    db.get_engine(reset=True)
    yield
    config.DB_PATH, config.DATABASE_URL = old_path, old_url
    db.get_engine(reset=True)


@pytest.mark.parametrize("raw,exp", [
    ("R$ 1.299,90", 1299.9), ("R$ 89,00", 89.0), ("1299.90", 1299.9),
    ("1.299", 1299.0), ("R$\xa02.500", 2500.0), (49.9, 49.9), ("", None), (None, None)])
def test_parse_brl(raw, exp):
    assert parse_brl(raw) == exp


def _assess(price, hist, **kw):
    return assess_price(price, hist, drop_pct=0.2, min_points=3, **kw)


def test_assess_below_normal_and_historic_low():
    a = _assess(80, [100, 100, 90])
    assert a.hit and a.reason_code == "historic_low" and a.normal_price == 100 and a.min_price == 90
    a = _assess(80, [100, 70, 100])
    assert a.hit and a.reason_code == "below_normal"
    assert not _assess(85, [100, 100, 100]).hit
    assert not _assess(10, [100]).hit  # histórico insuficiente
    assert _assess(1400, [], target_price=1500).reason_code == "target_price"


def test_assess_fake_promo_is_not_a_deal():
    """Sobe de 100 para 150 e "baixa" para 105: caiu 30% vs o último, mas está no normal."""
    a = _assess(105, [100, 100, 100, 100, 150])
    assert not a.hit and a.fake_promo and "promoção falsa" in a.reason


def test_assess_median_ignores_inflated_spike():
    """A média seria puxada pelo pico; a mediana não."""
    assert not _assess(110, [100, 100, 100, 400, 400]).hit


def test_assess_below_market_from_other_stores():
    a = _assess(70, [], market_prices=[100, 105, 95])
    assert a.hit and a.reason_code == "below_market" and a.market_price == 100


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
    """Produto → variações (cada uma com loja + link) → histórico; nome e URL não duplicam."""
    with db.connect() as session:
        db.init(session)
        p, created = db.get_or_create_product(session, "PlayStation 5")
        assert created
        same, created = db.get_or_create_product(session, "  playstation   5 ")
        assert same.id == p.id and not created
        v1, _ = db.upsert_variation(session, p.id, name="800GB", url="https://www.amazon.com.br/ps5",
                                    title="PS5 800GB", gtin="7891000100103", target_price=3500)
        again, created = db.upsert_variation(session, p.id, name="800GB",
                                             url="https://www.amazon.com.br/ps5", title="x")
        assert again.id == v1.id and not created
        v2, _ = db.upsert_variation(session, p.id, name="800GB", url="https://extra.com.br/ps5",
                                    title="PS5 800GB", gtin="123")  # GTIN inválido é descartado
        assert v1.store == "amazon.com.br" and v1.target_price_cents == 350000
        assert v2.gtin is None
        db.add_price(session, v1.id, 3600)
        db.add_price(session, v1.id, 3400)
        assert db.history_prices(session, v1.id, 30) == [3600, 3400]
        assert db.history_prices(session, v2.id, 30) == []
        ctx = db.variation_context(session, v1.id)
        assert ctx["product_name"] == "PlayStation 5" and ctx["name"] == "800GB"
        assert ctx["gtin"] == "7891000100103" and ctx["target_price"] == 3500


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
        assert run_cycle(items=[item(250)])["candidates"] == 0
    s = run_cycle(items=[item(150)])
    assert s["scraped"] == 1 and s["candidates"] == 1 and s["alerts"] == 1
    assert s["markets"] == ["FakeML"]
    assert s["sync"]["skipped"] is True
    assert "Lucro estimado" in sent[-1]
    assert run_cycle(items=[item(150)])["alerts"] == 0
    assert run_cycle(items=[item(140)])["alerts"] == 1

    with db.connect() as session:
        d = session.scalars(select(Deal).where(Deal.alert_status == "sent").order_by(Deal.id)).first()
        assert d.quotes[0].channel == "FakeML" and d.quotes[0].median_price_cents == 30000
        assert d.reason_code == "historic_low" and d.normal_price_cents == 25000


def test_drop_only_alert_is_deduped(monkeypatch):
    sent = []
    monkeypatch.setattr(
        "app.scraping.compare.notifier.send",
        lambda t, **kwargs: sent.append(t) or True,
    )
    monkeypatch.setattr("app.scraping.cycle.all_marketplaces", lambda conn: [])
    item = lambda p: Scraped("loja", "https://loja/y", "Air Fryer A&B <4L>", p, target_price=300)  # noqa: E731
    assert run_cycle(items=[item(290)])["alerts"] == 1
    assert run_cycle(items=[item(290)])["alerts"] == 0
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


def _catalog(session, product: str, variation: str, url: str, **kw):
    p, _ = db.get_or_create_product(session, product)
    v, _ = db.upsert_variation(session, p.id, name=variation, url=url, title=f"{product} {variation}", **kw)
    return v


def test_cycle_uses_active_variations_not_yaml(monkeypatch):
    """run_cycle() sem items lê as variações ativas do DB e monta jobs jsonld."""
    captured = {}

    def fake_scrape(sites):
        captured["sites"] = sites
        return []

    monkeypatch.setattr("app.scraping.cycle.scrape_all", fake_scrape)
    monkeypatch.setattr("app.scraping.cycle.all_marketplaces", lambda conn: [])

    def body():
        with db.connect() as session:
            db.init(session)
            v = _catalog(session, "Headset", "Pro", "https://amazon.com.br/hs-1", target_price=200)
            _catalog(session, "Headset", "Off", "https://extra.com.br/hs-off", enabled=False)
            vid = v.id

        summary = run_cycle()
        assert summary["scraped"] == 0 and summary["candidates"] == 0
        assert len(captured["sites"]) == 1
        job = captured["sites"][0]
        assert job["name"] == "amazon.com.br" and job["mode"] == "jsonld"
        assert job["urls"] == [{"url": "https://amazon.com.br/hs-1", "target_price": 200, "variation_id": vid}]

    _with_fresh_db(body)


def test_hunt_updates_price_history_for_registered_variation(monkeypatch):
    monkeypatch.setattr("app.scraping.compare.notifier.send", lambda t, **kwargs: True)
    monkeypatch.setattr("app.scraping.cycle.all_marketplaces", lambda conn: [])

    def body():
        with db.connect() as session:
            db.init(session)
            vid = _catalog(session, "Console", "1TB", "https://loja.com/console-1tb", target_price=3500).id

        item = lambda p: Scraped(  # noqa: E731
            "loja.com", "https://loja.com/console-1tb", "Console 1TB", p, variation_id=vid,
        )
        for price in (4000, 3900, 3800):
            assert run_cycle(items=[item(price)])["candidates"] == 0
        drop = run_cycle(items=[item(3000)])
        assert drop["candidates"] == 1 and drop["alerts"] == 1

        with db.connect() as session:
            v = session.get(Variation, vid)
            assert v.last_price_cents == 300000 and v.last_status == "ok"
            assert db.history_prices(session, vid, 30) == [4000, 3900, 3800, 3000]
            deal = session.scalars(select(Deal).where(Deal.variation_id == vid)).first()
            assert deal is not None and deal.reason_code == "target_price"

    _with_fresh_db(body)


def test_failures_disable_variation_after_limit(monkeypatch):
    monkeypatch.setattr("app.scraping.cycle.all_marketplaces", lambda conn: [])
    monkeypatch.setattr(config, "MAX_FAILURES", 2)

    def body():
        with db.connect() as session:
            db.init(session)
            vid = _catalog(session, "Mouse", "default", "https://loja.com/mouse").id
        broken = Scraped("loja.com", "https://loja.com/mouse", "", None, variation_id=vid, status="error")
        run_cycle(items=[broken])
        run_cycle(items=[broken])
        with db.connect() as session:
            v = session.get(Variation, vid)
            assert v.consecutive_failures == 2 and v.last_status == "error" and v.enabled is False

    _with_fresh_db(body)


def test_market_value_from_same_variation_in_other_stores(monkeypatch):
    """Mesmo GTIN em outra loja vira o valor de mercado da variação."""
    monkeypatch.setattr("app.scraping.compare.notifier.send", lambda t, **kwargs: True)
    monkeypatch.setattr("app.scraping.cycle.all_marketplaces", lambda conn: [])

    def body():
        with db.connect() as session:
            db.init(session)
            a = _catalog(session, "TV", "50pol", "https://a.com/tv", gtin="7891000100103").id
            b = _catalog(session, "TV", "50pol", "https://b.com/tv", gtin="7891000100103").id
        run_cycle(items=[Scraped("b.com", "https://b.com/tv", "TV", 2000, variation_id=b)])
        s = run_cycle(items=[Scraped("a.com", "https://a.com/tv", "TV", 1500, variation_id=a)])
        assert s["candidates"] == 1
        with db.connect() as session:
            d = session.scalars(select(Deal).where(Deal.variation_id == a)).one()
            assert d.reason_code == "below_market" and d.market_price_cents == 200000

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
    assert "products" in stats and "variations" in stats and "variations_failing" in stats
    assert c.get("/").status_code == 200


def test_failed_send_keeps_deal_unalerted_and_retries(monkeypatch):
    """I4: se o Telegram falhar, o deal não fica alertado e o próximo ciclo tenta de novo."""
    outcomes = [False, True]
    monkeypatch.setattr(
        "app.scraping.compare.notifier.send", lambda t, **kw: outcomes.pop(0),
    )
    monkeypatch.setattr("app.scraping.cycle.all_marketplaces", lambda conn: [])
    item = lambda p: Scraped("loja", "https://loja/z", "Liquidificador Z", p, target_price=100)  # noqa: E731
    assert run_cycle(items=[item(90)])["alerts"] == 0
    assert run_cycle(items=[item(90)])["alerts"] == 1
    with db.connect() as session:
        flags = [d.alert_status for d in session.scalars(select(Deal).order_by(Deal.id))]
    assert flags == ["failed", "sent"]


def test_one_bad_item_does_not_drop_the_others(monkeypatch):
    """I3: savepoint por item."""
    monkeypatch.setattr("app.scraping.cycle.all_marketplaces", lambda conn: [])
    ok = Scraped("loja", "https://loja/ok", "Produto OK", 50)
    bad = Scraped("loja", "https://loja/bad", "Produto Bad", 50, variation_id=999999)
    s = run_cycle(items=[bad, ok])
    assert s["scraped"] == 2
    with db.connect() as session:
        assert db.get_variation_by_url(session, "https://loja/ok") is not None


def test_queue_takes_never_checked_first_then_most_overdue_and_backs_off(monkeypatch):
    monkeypatch.setattr("app.scraping.cycle.all_marketplaces", lambda conn: [])
    monkeypatch.setattr(config, "CHECK_INTERVAL_MIN", 60)

    def body():
        from app.database.session import ago
        with db.connect() as session:
            db.init(session)
            old = _catalog(session, "Q", "old", "https://loja.com/q-old")
            newer = _catalog(session, "Q", "newer", "https://loja.com/q-new")
            never = _catalog(session, "Q", "never", "https://loja.com/q-never")
            future = _catalog(session, "Q", "future", "https://loja.com/q-future")
            old.next_check_at = ago(hours=3)
            newer.next_check_at = ago(hours=1)
            future.next_check_at = db.ahead(minutes=30)
            ids = (old.id, newer.id, never.id, future.id)
        with db.connect() as session:
            assert [v.id for v in db.due_variations(session, 10)] == [ids[2], ids[0], ids[1]]
            assert [v.id for v in db.due_variations(session, 1)] == [ids[2]]
        # sucesso: próxima em ~60 min; erro: backoff 2x
        run_cycle(items=[Scraped("loja.com", "u", "T", 10, variation_id=ids[0]),
                         Scraped("loja.com", "u", "", None, variation_id=ids[1], status="error")])
        with db.connect() as session:
            ok, bad = session.get(Variation, ids[0]), session.get(Variation, ids[1])
            assert db.ahead(minutes=55) < ok.next_check_at < db.ahead(minutes=65)
            assert db.ahead(minutes=115) < bad.next_check_at < db.ahead(minutes=125)
            assert [v.id for v in db.due_variations(session, 10)] == [ids[2]]

    _with_fresh_db(body)


def test_cycle_scrapes_only_one_batch(monkeypatch):
    captured = {}
    monkeypatch.setattr("app.scraping.cycle.scrape_all", lambda sites: captured.setdefault("s", sites) and [])
    monkeypatch.setattr("app.scraping.cycle.all_marketplaces", lambda conn: [])
    monkeypatch.setattr(config, "CHECK_BATCH_SIZE", 2)

    def body():
        with db.connect() as session:
            db.init(session)
            for i in range(5):
                _catalog(session, "Lote", f"v{i}", f"https://loja.com/l{i}")
        run_cycle()
        assert sum(len(job["urls"]) for job in captured["s"]) == 2

    _with_fresh_db(body)


def test_lease_and_per_item_persistence_survive_a_killed_batch(monkeypatch):
    """Lote morto no meio: o que foi coletado fica salvo e o próximo lote pega outras."""
    monkeypatch.setattr("app.scraping.cycle.all_marketplaces", lambda conn: [])
    monkeypatch.setattr(config, "CHECK_BATCH_SIZE", 2)

    def body():
        with db.connect() as session:
            db.init(session)
            ids = [_catalog(session, "K", f"v{i}", f"https://loja.com/k{i}").id for i in range(4)]

        def dies_after_first(sites):
            urls = [u for s in sites for u in s["urls"]]
            yield Scraped("loja.com", urls[0]["url"], "T", 50, variation_id=urls[0]["variation_id"])
            raise SystemExit("processo morto")

        monkeypatch.setattr("app.scraping.cycle.scrape_all", dies_after_first)
        with pytest.raises(SystemExit):
            run_cycle()
        with db.connect() as session:
            first = session.get(Variation, ids[0])
            assert first.last_price_cents == 5000  # gravado antes de morrer
            due = [v.id for v in db.due_variations(session, 10)]
            assert due == ids[2:]  # o 2º ficou reservado; o próximo lote pega outras

    _with_fresh_db(body)
