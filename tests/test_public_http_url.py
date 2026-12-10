"""assert_public_http_url recusa SSRF / esquemas perigosos."""
from __future__ import annotations

import pytest

from app.security.urls import assert_public_http_url


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "http://127.0.0.1",
        "http://169.254.169.254",
        "http://10.0.0.1",
        "javascript:alert(1)",
    ],
)
def test_assert_public_http_url_rejects(url):
    from app.security.urls import _resolve_host_ips

    _resolve_host_ips.cache_clear()
    with pytest.raises(ValueError):
        assert_public_http_url(url)


def test_assert_public_http_url_accepts_public(monkeypatch):
    from app.security.urls import _resolve_host_ips

    _resolve_host_ips.cache_clear()

    def fake_getaddrinfo(host, port, *a, **k):
        assert host == "example.com"
        return [(None, None, None, None, ("93.184.216.34", port))]

    monkeypatch.setattr("app.security.urls.socket.getaddrinfo", fake_getaddrinfo)
    assert_public_http_url("https://example.com/path")
