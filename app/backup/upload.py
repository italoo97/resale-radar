"""Upload S3-compatível para Cloudflare R2."""
from __future__ import annotations

import logging
from pathlib import Path

from app import config

log = logging.getLogger(__name__)


def r2_configured() -> bool:
    return bool(
        config.R2_ACCOUNT_ID
        and config.R2_ACCESS_KEY_ID
        and config.R2_SECRET_ACCESS_KEY
        and config.R2_BUCKET
    )


def _client():
    import boto3
    from botocore.client import Config as BotoConfig

    endpoint = (
        config.R2_ENDPOINT
        or f"https://{config.R2_ACCOUNT_ID}.r2.cloudflarestorage.com"
    )
    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=config.R2_ACCESS_KEY_ID,
        aws_secret_access_key=config.R2_SECRET_ACCESS_KEY,
        region_name="auto",
        config=BotoConfig(signature_version="s3v4"),
    )


def upload_file(local: Path, key: str) -> str:
    client = _client()
    client.upload_file(str(local), config.R2_BUCKET, key)
    log.info("r2 put s3://%s/%s (%d bytes)", config.R2_BUCKET, key, local.stat().st_size)
    return key


def upload_snapshot(meta: dict, *, prefix: str = "backups") -> list[str]:
    """Sobe sqlite + json + meta sob `prefix/<stamp>/`."""
    if not r2_configured():
        raise RuntimeError(
            "R2 não configurado (R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_BUCKET)"
        )
    stamp = meta["stamp"]
    keys = []
    mapping = {
        "ofertas.db": meta["sqlite"],
        "catalog.json": meta["json"],
        "meta.json": str(Path(meta["sqlite"]).parent / "meta.json"),
    }
    for name, path in mapping.items():
        key = f"{prefix.rstrip('/')}/{stamp}/{name}"
        keys.append(upload_file(Path(path), key))
    return keys
