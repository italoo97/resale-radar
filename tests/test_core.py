import os
import tempfile

import pytest

os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "t.db")

from app import config, db, engines  # noqa: E402
from app.marketplaces.base import Listing, Marketplace  # noqa: E402
from app.matching import same_product, score  # noqa: E402
from app.pricing import evaluate_channel, is_below_normal, parse_brl, worth_it  # noqa: E402
from app.scraper import Scraped, parse_jsonld_blocks  # noqa: E402


@pytest.mark.parametrize("raw,exp", [
    ("R$ 1.299,90", 1299.9), ("R$ 89,00", 89.0), ("1299.90", 1299.9),
    ("1.299", 1299.0), ("R$\xa02.500", 2500.0), (49.9, 49.9), ("", None), (None, None)])
def test_parse_brl(raw, exp):
    assert parse_brl(raw) == exp


def test_below_normal():
    assert is_below_normal(80, [100, 100, 100], 0.2, 3)[0]
    assert not is_below_normal(85, [100, 100, 100], 0.2, 3)[0]
    assert not is_below_normal(10, [100], 0.2, 3)[0]            # histórico curto
    assert is_below_normal(1400, [], 0.2, 3, target_price=1500)[0]


def test_channel_margin():
    r = evaluate_channel("ML", 100, [200, 210, 190], fee_pct=0.14, fixed_fee=6, shipping=0)
    assert r.market_price == 200 and r.net == 166 and r.profit == 66
    assert worth_it(r, 0.15, 20)
    assert not worth_it(evaluate_channel("ML", 160, [200], 0.14, 6, 0), 0.15, 20)


def test_matching():
    a = "Apple iPhone 15 128GB Preto"
    assert score(a, "iPhone 15 128 GB Apple preto lacrado") >= 80
    assert score(a, "Capinha iPhone 15 128GB") == 0              # acessório
    assert score(a, "Apple iPhone 15 256GB Preto") == 0           # outra variação
    assert same_product("x", "07891234567890", "y", "7891234567890", 80)


def test_jsonld():
    blocks = ['{"@context":"https://schema.org","@graph":[{"@type":"Product","name":"Fone X",'
              '"gtin13":"7891234567890","image":["a.jpg"],"offers":{"@type":"Offer","price":"199.90",'
              '"availability":"https://schema.org/InStock"}}]}', "lixo{"]
    p = parse_jsonld_blocks(blocks)
    assert p == {"title": "Fone X", "price": 199.9, "gtin": "7891234567890", "image": "a.jpg", "available": True}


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
    monkeypatch.setattr("app.notifier.send", lambda t: sent.append(t) or True)
    monkeypatch.setattr(engines, "all_marketplaces", lambda conn: [FakeMarket()])
    item = lambda p: Scraped("loja", "https://loja/x", "Fone Bluetooth X Pro Preto", p)  # noqa: E731

    for _ in range(3):                                   # cria histórico em R$ 250
        assert engines.run_cycle(items=[item(250)])["candidates"] == 0
    s = engines.run_cycle(items=[item(150)])             # cai 40%
    assert s == {"scraped": 1, "candidates": 1, "alerts": 1, "markets": ["FakeML"]}
    assert "Lucro estimado" in sent[-1]
    assert engines.run_cycle(items=[item(150)])["alerts"] == 0   # não repete alerta igual
    assert engines.run_cycle(items=[item(140)])["alerts"] == 1   # caiu mais: alerta de novo

    with db.connect() as conn:
        d = conn.execute("SELECT * FROM deals WHERE alerted=1 ORDER BY id LIMIT 1").fetchone()
        assert d["best_channel"] == "FakeML" and d["market_price"] == 300


def test_drop_only_alert_is_deduped(monkeypatch):
    """Sem marketplace: alerta a queda uma vez, não a cada ciclo."""
    sent = []
    monkeypatch.setattr("app.notifier.send", lambda t: sent.append(t) or True)
    monkeypatch.setattr(engines, "all_marketplaces", lambda conn: [])
    item = lambda p: Scraped("loja", "https://loja/y", "Air Fryer A&B <4L>", p, target_price=300)  # noqa: E731
    assert engines.run_cycle(items=[item(290)])["alerts"] == 1
    assert engines.run_cycle(items=[item(290)])["alerts"] == 0
    assert len(sent) == 1 and "A&amp;B &lt;4L&gt;" in sent[0]   # HTML escapado pro Telegram


def test_api():
    from fastapi.testclient import TestClient
    from app.api import app
    config.PORTAL_TOKEN = "s3"
    c = TestClient(app)
    assert c.get("/api/stats").status_code == 401
    r = c.get("/api/deals", headers={"X-Token": "s3"})
    assert r.status_code == 200 and isinstance(r.json(), list)
    assert c.get("/").status_code == 200
