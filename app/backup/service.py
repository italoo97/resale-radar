"""Orquestra snapshot local → R2 + retenção."""
from __future__ import annotations

import logging
from pathlib import Path

from app import config
from app.backup.retention import apply_retention
from app.backup.snapshot import create_local_snapshot
from app.backup.upload import r2_configured, upload_snapshot

log = logging.getLogger(__name__)


def run_backup(*, upload: bool = True, retain: bool = True, out_root: Path | None = None) -> dict:
    meta = create_local_snapshot(out_root=out_root)
    result: dict = {"ok": True, "local": meta, "uploaded_keys": [], "retention": None}

    if upload:
        if not r2_configured():
            result["upload_skipped"] = True
            result["upload_reason"] = "r2_not_configured"
            log.info("backup: snapshot local ok; upload R2 pulado (creds ausentes)")
        else:
            result["uploaded_keys"] = upload_snapshot(meta, prefix=config.BACKUP_PREFIX)
            if retain:
                result["retention"] = apply_retention(
                    keep=config.BACKUP_RETAIN_COUNT, prefix=config.BACKUP_PREFIX,
                )
    log.info("backup: %s", {k: result[k] for k in result if k != "local"})
    return result
