#!/usr/bin/env python3
"""Smoke E2E free-tier — reporta pass/fail por etapa (sem imprimir secrets).

Uso: .venv/bin/python scripts/e2e_smoke.py
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import traceback
from dataclasses import asdict, dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Isola DB do smoke (não polui data/ofertas.db de produção local)
_smoke_db = Path(tempfile.mkdtemp()) / "e2e_smoke.db"
os.environ["DB_PATH"] = str(_smoke_db)
os.environ.pop("DATABASE_URL", None)  # local SQLite no runner; remoto só no sync step


@dataclass
class Step:
    id: str
    title: str
    status: str  # pass | fail | skip
    detail: str = ""


def _run() -> list[Step]:
    steps: list[Step] = []

    def add(sid: str, title: str, status: str, detail: str = "") -> None:
        steps.append(Step(sid, title, status, detail))
        print(f"[{status.upper():4}] {sid}: {title}" + (f" — {detail}" if detail else ""))

    # --- 0. env presence (no values) ---
    from app import config

    # reload DATABASE_URL from .env for sync step later
    env_path = ROOT / ".env"
    remote_url_set = bool(config.DATABASE_URL)
    if env_path.exists() and not remote_url_set:
        # settings already loaded; check os.environ after setdefault from settings import
        pass

    add(
        "env-telegram",
        "TELEGRAM_TOKEN + TELEGRAM_CHAT_ID presentes",
        "pass" if (config.TELEGRAM_TOKEN and config.TELEGRAM_CHAT_ID) else "fail",
    )
    add(
        "env-portal",
        "PORTAL_TOKEN presente",
        "pass" if config.PORTAL_TOKEN else "skip",
        "auth portal/API",
    )
    add(
        "env-supabase",
        "DATABASE_URL presente (sync remoto)",
        "pass" if config.DATABASE_URL else "skip",
    )
    add(
        "env-telegram-worker",
        "TELEGRAM_WORKER_URL (alerta via Worker)",
        "pass" if config.TELEGRAM_WORKER_URL else "skip",
        "fallback = Telegram direto no runner",
    )
    add(
        "env-r2",
        "Credenciais R2",
        "pass" if (config.R2_ACCOUNT_ID and config.R2_ACCESS_KEY_ID) else "skip",
        "backup local ainda funciona",
    )

    # --- 1. MCP register ---
    try:
        from app import database as db
        from app.mcp.service import (
            list_catalog,
            register_listing,
            register_product_class,
            register_variation,
        )

        db.get_engine(reset=True)
        c = register_product_class("E2E Smoke Class")
        v = register_variation(c["id"], "default", gtin="000")
        l = register_listing(
            v["id"], "e2e", "https://e2e.example/item-smoke", "E2E Item", target_price=100,
        )
        tree = list_catalog(class_id=c["id"])
        assert tree["count_classes"] == 1
        add("mcp-register", "MCP register_* + list_catalog", "pass", f"listing_id={l['id']}")
        listing_id = l["id"]
    except Exception as e:
        add("mcp-register", "MCP register_* + list_catalog", "fail", str(e))
        listing_id = None

    # --- 2. Runner cycle (injected items, no Playwright) ---
    try:
        from app.scraping import engines
        from app.scraping.types import Scraped

        def _noop_markets(conn):
            return []

        import app.scraping.cycle as cycle_mod

        cycle_mod.all_marketplaces = _noop_markets  # type: ignore
        item = Scraped(
            "e2e", "https://e2e.example/item-smoke", "E2E Item", 90.0,
            listing_id=listing_id, target_price=100,
        )
        summary = engines.run_cycle(items=[item])
        assert "scraped" in summary
        add("runner-cycle", "Runner run_cycle (item injetado)", "pass", str(summary))
    except Exception as e:
        add("runner-cycle", "Runner run_cycle (item injetado)", "fail", str(e))

    # --- 3. Sync Supabase ---
    try:
        # Restore DATABASE_URL from settings (was set at import from .env)
        if not config.DATABASE_URL:
            add("sync-supabase", "Sync SQLite → Supabase", "skip", "DATABASE_URL vazio")
        else:
            from app.sync import sync_to_supabase
            from app.database.session import get_remote_engine

            get_remote_engine(reset=True)
            out = sync_to_supabase(ensure_remote_schema=True)
            if out.get("skipped"):
                add("sync-supabase", "Sync SQLite → Supabase", "skip", out.get("reason", ""))
            elif out.get("error"):
                add("sync-supabase", "Sync SQLite → Supabase", "fail", str(out["error"]))
            else:
                add("sync-supabase", "Sync SQLite → Supabase", "pass", f"counts={out.get('counts')}")
    except Exception as e:
        add("sync-supabase", "Sync SQLite → Supabase", "fail", str(e)[:200])

    # --- 4. Telegram ---
    try:
        from app import notifications as notifier

        ok = notifier.send("✅ E2E smoke ofertas (direto)")
        add(
            "telegram",
            "Telegram send (direto ou Worker)",
            "pass" if ok else "fail",
            "via_worker" if config.TELEGRAM_WORKER_URL else "direct",
        )
    except Exception as e:
        add("telegram", "Telegram send", "fail", str(e)[:200])

    # --- 5. Portal / FastAPI ---
    try:
        from fastapi.testclient import TestClient
        from app.api import app

        token = config.PORTAL_TOKEN or "e2e"
        config.PORTAL_TOKEN = token
        client = TestClient(app)
        h = client.get("/health")
        assert h.status_code == 200 and h.json().get("ok")
        r = client.get("/api/stats", headers={"X-Token": token})
        assert r.status_code == 200
        add("portal-api", "FastAPI /health + /api/stats (X-Token)", "pass")
    except Exception as e:
        add("portal-api", "FastAPI /health + /api/stats", "fail", str(e)[:200])

    # --- 6. MCP read tool ---
    try:
        from app.mcp.ops import list_deals
        from app.mcp.server import mcp

        deals = list_deals(limit=5)
        tools = asyncio.run(mcp.list_tools())
        names = {t.name for t in tools}
        assert "list_deals" in names
        add("mcp-list-deals", "MCP tool list_deals", "pass", f"count={deals.get('count')}")
    except Exception as e:
        add("mcp-list-deals", "MCP tool list_deals", "fail", str(e)[:200])

    # --- 7. Cron/DO (código + wrangler dry-run, não deploy live) ---
    try:
        wrangler = ROOT / "cloudflare" / "wrangler.toml"
        text = wrangler.read_text(encoding="utf-8")
        assert "0 * * * *" in text
        assert "CycleScheduler" in text
        sched = (ROOT / "cloudflare" / "src" / "scheduler" / "cycle_scheduler.ts").read_text()
        assert "tryAcquire" in sched or "tick" in sched
        add(
            "cron-do",
            "Cron/DO configurados no código",
            "pass",
            "deploy live NÃO verificado neste smoke",
        )
    except Exception as e:
        add("cron-do", "Cron/DO configurados", "fail", str(e)[:200])

    # --- 8. Worker API live ---
    add(
        "worker-api-live",
        "Worker Cloudflare deploy + /api/* live",
        "skip",
        "requer wrangler deploy + SUPABASE_URL secrets na conta CF",
    )

    # --- 9. Backup local ---
    try:
        from app.backup import run_backup

        out = run_backup(upload=True, retain=False, out_root=Path(tempfile.mkdtemp()) / "b")
        assert out.get("ok")
        status = "pass" if out.get("local") else "fail"
        detail = "local ok"
        if out.get("upload_skipped"):
            detail += "; R2 upload skipped"
        add("backup", "Backup snapshot local (+ R2 se creds)", status, detail)
    except Exception as e:
        add("backup", "Backup snapshot", "fail", str(e)[:200])

    return steps


def main() -> int:
    print("=== E2E smoke ofertas (free-tier) ===")
    print(f"smoke DB: {_smoke_db}")
    try:
        steps = _run()
    except Exception:
        traceback.print_exc()
        return 2

    passed = sum(1 for s in steps if s.status == "pass")
    failed = sum(1 for s in steps if s.status == "fail")
    skipped = sum(1 for s in steps if s.status == "skip")
    summary = {"pass": passed, "fail": failed, "skip": skipped, "steps": [asdict(s) for s in steps]}
    out = ROOT / "docs" / "e2e-smoke-last-run.json"
    out.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\nSummary: pass={passed} fail={failed} skip={skipped}")
    print(f"Wrote {out}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
