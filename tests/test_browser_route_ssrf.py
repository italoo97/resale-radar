"""_route aborta requests para destinos não públicos."""
from __future__ import annotations

from types import SimpleNamespace

from app.scraping.browser import Browser
from app.security import urls as urls_mod


class _FakeRoute:
    def __init__(self, url: str, resource_type: str = "xhr"):
        self.request = SimpleNamespace(
            url=url,
            resource_type=resource_type,
            is_navigation_request=lambda: False,
        )
        self.aborted = False
        self.continued = False

    def abort(self):
        self.aborted = True

    def continue_(self):
        self.continued = True


def test_route_aborts_private_ip(monkeypatch):
    urls_mod._resolve_host_ips.cache_clear()
    monkeypatch.setattr(urls_mod, "_resolve_host_ips", lambda host, port: ("10.0.0.1",))

    for lean in (True, False):
        browser = Browser(lean=lean)
        route = _FakeRoute("http://evil.example/x", resource_type="document")
        browser._route(route)
        assert route.aborted is True and route.continued is False


def test_lean_mode_blocks_everything_but_the_document(monkeypatch):
    monkeypatch.setattr(urls_mod, "_resolve_host_ips", lambda host, port: ("93.184.216.34",))
    called = []
    monkeypatch.setattr("app.scraping.browser.assert_public_http_url", lambda u: called.append(u))
    b = Browser(lean=True)
    for kind in ("script", "stylesheet", "xhr", "fetch", "image"):
        r = _FakeRoute("https://loja.com/x", resource_type=kind)
        b._route(r)
        assert r.aborted and not r.continued
    assert called == []  # bloqueado antes do DNS
    doc = _FakeRoute("https://loja.com/p", resource_type="document")
    b._route(doc)
    assert doc.continued and called == ["https://loja.com/p"]
