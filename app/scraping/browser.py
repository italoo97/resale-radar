"""Chromium headless via Playwright."""
from __future__ import annotations

import os
import random
import time

from app.security.urls import assert_public_http_url

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0 Safari/537.36")


class Browser:
    def __init__(self, *, lean: bool = True):
        # lean: só o documento HTML (o JSON-LD e o preço da Amazon vêm nele). Scripts, CSS,
        # imagens e chamadas de API são bloqueados: ~10x menos requisições e CPU.
        self.lean = lean

    def __enter__(self):
        from playwright.sync_api import sync_playwright  # import tardio: testes não precisam
        self._pw = sync_playwright().start()
        # ponytail: sandbox desligado; o container roda como não-root. Para ligar,
        # teste na VM com um perfil seccomp do Chromium.
        self._browser = self._pw.chromium.launch(
            headless=True,
            chromium_sandbox=False,
            executable_path=os.getenv("CHROMIUM_PATH") or None,
        )
        self.ctx = self._browser.new_context(user_agent=UA, locale="pt-BR",
                                             viewport={"width": 1366, "height": 900})
        self.ctx.route("**/*", self._route)
        return self

    def _route(self, route):
        req = route.request
        if self.lean and req.resource_type != "document":
            return route.abort()  # antes do DNS: bloquear custa quase nada
        # Valida todas as requisições (não só navigation).
        # ponytail: o pedido redirecionado ainda é enviado, mas a resposta não é lida;
        # a evolução é um proxy de saída.
        try:
            assert_public_http_url(req.url)
        except ValueError:
            return route.abort()
        if req.resource_type in ("image", "font", "media"):
            return route.abort()
        return route.continue_()

    def __exit__(self, *a):
        self._browser.close()
        self._pw.stop()

    def open(self, url: str, wait_for: str | None = None):
        page = self.ctx.new_page()
        page.goto(url, wait_until="domcontentloaded", timeout=45000)
        # Route não cobre o destino final de redirects — revalida page.url.
        try:
            assert_public_http_url(page.url)
        except ValueError:
            page.close()
            raise
        if wait_for:
            page.wait_for_selector(wait_for, timeout=20000)
        elif not self.lean:
            page.wait_for_timeout(2000)  # sem scripts (lean) não há o que esperar renderizar
        return page


def pause(site_cfg: dict) -> None:
    lo, hi = site_cfg.get("delay", [3, 8])
    time.sleep(random.uniform(lo, hi))
