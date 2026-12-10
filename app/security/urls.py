"""Validação de URLs públicas (anti-SSRF) para navegação Playwright e MCP."""
from __future__ import annotations

import functools
import ipaddress
import socket
from urllib.parse import urlparse


@functools.lru_cache(maxsize=1024)
def _resolve_host_ips(host: str, port: int) -> tuple[str, ...]:
    infos = socket.getaddrinfo(host, port)
    return tuple(info[4][0] for info in infos)


def assert_public_http_url(url: str) -> None:
    """Recusa esquemas não-http(s), host ausente e IPs não-globais.

    # ponytail: valida o DNS na hora da checagem; DNS rebinding entre a checagem e a
    # conexão não é coberto. Se precisar, passe por um proxy de saída com allowlist.
    """
    raw = (url or "").strip()
    if not raw:
        raise ValueError("url vazia")
    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"esquema não permitido: {parsed.scheme or '(vazio)'}")
    host = parsed.hostname
    if not host:
        raise ValueError("hostname obrigatório")

    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        addrs = _resolve_host_ips(host, port)
    except socket.gaierror as e:
        raise ValueError(f"DNS falhou para {host}: {e}") from e

    if not addrs:
        raise ValueError(f"DNS sem endereços para {host}")

    for addr in addrs:
        ip = ipaddress.ip_address(addr)
        if not ip.is_global:
            raise ValueError(f"destino não público: {ip}")
