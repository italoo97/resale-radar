"""Orquestra sync cache SQLite → Supabase (DATABASE_URL)."""
from __future__ import annotations

import logging

from app.database import repository as repo
from app.database.session import (
    SessionLocal,
    get_engine,
    remote_connect,
    remote_database_url,
    upgrade_remote_to_head,
)
from app.sync.export import export_catalog
from app.sync.upsert import upsert_payload

log = logging.getLogger(__name__)

_INCREMENTAL_TABLES = ("price_history", "deals", "market_quotes")


def _wm_key(table: str) -> str:
    return f"sync_wm_{table}"


def _read_watermarks(session) -> dict[str, int]:
    out: dict[str, int] = {}
    for table in _INCREMENTAL_TABLES:
        raw = repo.kv_get(session, _wm_key(table))
        out[table] = int(raw) if raw else 0
    return out


def _advance_watermarks(session, payload: dict[str, list[dict]]) -> None:
    for table in _INCREMENTAL_TABLES:
        rows = payload.get(table) or []
        if not rows:
            continue
        max_id = max(int(r["id"]) for r in rows)
        repo.kv_set(session, _wm_key(table), str(max_id))


def sync_to_supabase(*, ensure_remote_schema: bool = True) -> dict:
    """Upsert catálogo / price_history / deals no remoto (sem `kv`).

    `price_history` e `deals` são incrementais (`id > sync_wm_*` no kv local).
    Sem `DATABASE_URL`: no-op `{skipped: true}`.
    """
    if not remote_database_url():
        summary = {"skipped": True, "reason": "DATABASE_URL vazio"}
        log.info("sync supabase: %s", summary)
        return summary

    get_engine()
    local = SessionLocal()
    try:
        after_ids = _read_watermarks(local)
        payload = export_catalog(local, after_ids=after_ids)
    finally:
        local.close()

    if ensure_remote_schema:
        upgrade_remote_to_head()

    with remote_connect() as remote:
        counts = upsert_payload(remote, payload)

    local = SessionLocal()
    try:
        _advance_watermarks(local, payload)
        local.commit()
    except Exception:
        local.rollback()
        raise
    finally:
        local.close()

    summary = {"skipped": False, "counts": counts}
    log.info("sync supabase: %s", summary)
    return summary
