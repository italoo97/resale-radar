"""_route aborta requests para destinos não públicos."""
from __future__ import annotations

from types import SimpleNamespace

from app.scraping.browser import Browser
from app.security import urls as urls_mod


class _FakeRoute:
    def __init__(self, url: str):
        self.request = SimpleNamespace(
            url=url,
            resource_type="xhr",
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

    browser = Browser.__new__(Browser)
    route = _FakeRoute("http://evil.example/x")
    browser._route(route)
    assert route.aborted is True
    assert route.continued is False
