"""Retenção simples: mantém os N stamps mais recentes no prefixo R2."""
from __future__ import annotations

import logging
from collections import defaultdict

from app import config
from app.backup.upload import _client, r2_configured

log = logging.getLogger(__name__)


def list_stamp_keys(prefix: str = "backups") -> dict[str, list[str]]:
    """Agrupa keys por stamp (`backups/<stamp>/...`)."""
    client = _client()
    pfx = prefix.rstrip("/") + "/"
    stamps: dict[str, list[str]] = defaultdict(list)
    token = None
    while True:
        kwargs = {"Bucket": config.R2_BUCKET, "Prefix": pfx}
        if token:
            kwargs["ContinuationToken"] = token
        resp = client.list_objects_v2(**kwargs)
        for obj in resp.get("Contents") or []:
            key = obj["Key"]
            parts = key[len(pfx):].split("/", 1)
            if len(parts) < 2:
                continue
            stamps[parts[0]].append(key)
        if not resp.get("IsTruncated"):
            break
        token = resp.get("NextContinuationToken")
    return dict(stamps)


def apply_retention(*, keep: int | None = None, prefix: str = "backups") -> dict:
    if not r2_configured():
        return {"skipped": True, "reason": "r2_not_configured"}
    keep_n = keep if keep is not None else config.BACKUP_RETAIN_COUNT
    keep_n = max(1, int(keep_n))
    stamps = list_stamp_keys(prefix)
    ordered = sorted(stamps.keys(), reverse=True)
    keep_set = set(ordered[:keep_n])
    deleted: list[str] = []
    client = _client()
    for stamp in ordered[keep_n:]:
        for key in stamps[stamp]:
            client.delete_object(Bucket=config.R2_BUCKET, Key=key)
            deleted.append(key)
            log.info("r2 delete %s", key)
    return {
        "skipped": False,
        "kept_stamps": sorted(keep_set, reverse=True),
        "deleted_keys": deleted,
        "deleted_count": len(deleted),
    }
