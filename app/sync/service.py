"""Orquestra sync cache SQLite → Supabase (DATABASE_URL)."""
from __future__ import annotations

import logging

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


def sync_to_supabase(*, ensure_remote_schema: bool = True) -> dict:
    """Upsert catálogo / price_history / deals / kv no remoto.

    Sem `DATABASE_URL`: no-op `{skipped: true}`.
    """
    if not remote_database_url():
        summary = {"skipped": True, "reason": "DATABASE_URL vazio"}
        log.info("sync supabase: %s", summary)
        return summary

    get_engine()
    local = SessionLocal()
    try:
        payload = export_catalog(local)
    finally:
        local.close()

    if ensure_remote_schema:
        upgrade_remote_to_head()

    with remote_connect() as remote:
        counts = upsert_payload(remote, payload)

    summary = {"skipped": False, "counts": counts}
    log.info("sync supabase: %s", summary)
    return summary
