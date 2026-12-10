"""Aviso quando MCP HTTP não está em loopback."""
from __future__ import annotations

import logging

from app.mcp import server


def test_non_loopback_host_logs_access_warning(monkeypatch, caplog):
    ran = {}

    def fake_run(*, transport, host=None, port=None, streamable_http_path=None):
        ran["host"] = host
        ran["transport"] = transport

    monkeypatch.setattr(server.mcp, "run", fake_run)
    server.log.disabled = False
    with caplog.at_level(logging.WARNING, logger="app.mcp.server"):
        server.main(["--transport", "streamable-http", "--host", "0.0.0.0", "--port", "8765"])
    assert ran["host"] == "0.0.0.0"
    assert any("Cloudflare Access" in r.getMessage() for r in caplog.records)
