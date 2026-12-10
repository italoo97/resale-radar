"""Snapshot local + retenção (upload R2 mockado)."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

import pytest

os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "backup.db")
os.environ.pop("DATABASE_URL", None)

from app import config, database as db  # noqa: E402
from app.backup.retention import apply_retention  # noqa: E402
from app.backup.service import run_backup  # noqa: E402
from app.backup.snapshot import create_local_snapshot, prune_local_backups  # noqa: E402
from app.backup.upload import r2_configured  # noqa: E402

config.DATABASE_URL = ""
os.environ.pop("DATABASE_URL", None)


@pytest.fixture()
def local_db(tmp_path):
    path = str(tmp_path / "local.db")
    old = config.DB_PATH, config.DATABASE_URL
    config.DB_PATH = path
    config.DATABASE_URL = ""
    os.environ["DB_PATH"] = path
    db.get_engine(reset=True)
    with db.connect() as session:
        db.init(session)
        cid = db.create_product_class(session, "BackupClass")
        vid = db.create_variation(session, cid, "default")
        lid = db.create_listing(session, vid, "loja", "https://loja/b", "Item B")
        db.add_price(session, lid, 42)
    yield tmp_path
    config.DB_PATH, config.DATABASE_URL = old
    db.get_engine(reset=True)


def test_create_local_snapshot(local_db, tmp_path):
    meta = create_local_snapshot(out_root=tmp_path / "backups")
    assert Path(meta["sqlite"]).is_file()
    assert Path(meta["json"]).is_file()
    payload = json.loads(Path(meta["json"]).read_text())
    assert payload["product_classes"][0]["name"] == "BackupClass"
    assert payload["price_history"][0]["price"] == 42
    assert "kv" in payload


def test_prune_local_backups_keeps_newest(tmp_path):
    root = tmp_path / "backups"
    for name in ("20200101T000000Z", "20200201T000000Z", "20200301T000000Z"):
        (root / name).mkdir(parents=True)
        (root / name / "meta.json").write_text("{}")
    removed = prune_local_backups(root, keep=2)
    assert removed == ["20200101T000000Z"]
    left = sorted(p.name for p in root.iterdir() if p.is_dir())
    assert left == ["20200201T000000Z", "20200301T000000Z"]


def test_run_backup_skips_upload_without_r2(local_db, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "R2_ACCOUNT_ID", "")
    monkeypatch.setattr(config, "R2_ACCESS_KEY_ID", "")
    assert r2_configured() is False
    result = run_backup(out_root=tmp_path / "backups")
    assert result["ok"] and result.get("upload_skipped")
    assert Path(result["local"]["sqlite"]).exists()


def test_apply_retention_groups_and_deletes(monkeypatch):
    monkeypatch.setattr(config, "R2_ACCOUNT_ID", "acc")
    monkeypatch.setattr(config, "R2_ACCESS_KEY_ID", "key")
    monkeypatch.setattr(config, "R2_SECRET_ACCESS_KEY", "secret")
    monkeypatch.setattr(config, "R2_BUCKET", "ofertas-backups")
    monkeypatch.setattr(config, "BACKUP_RETAIN_COUNT", 2)

    deleted = []

    class FakeClient:
        def list_objects_v2(self, **kwargs):
            return {
                "Contents": [
                    {"Key": "backups/20200101T000000Z/ofertas.db"},
                    {"Key": "backups/20200101T000000Z/catalog.json"},
                    {"Key": "backups/20200201T000000Z/ofertas.db"},
                    {"Key": "backups/20200301T000000Z/ofertas.db"},
                    {"Key": "backups/20200301T000000Z/meta.json"},
                ],
                "IsTruncated": False,
            }

        def delete_object(self, Bucket, Key):
            deleted.append(Key)

    monkeypatch.setattr("app.backup.retention._client", lambda: FakeClient())
    out = apply_retention(keep=2, prefix="backups")
    assert out["skipped"] is False
    assert set(out["kept_stamps"]) == {"20200301T000000Z", "20200201T000000Z"}
    assert "backups/20200101T000000Z/ofertas.db" in deleted
