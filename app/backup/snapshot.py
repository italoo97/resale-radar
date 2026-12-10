"""Gera snapshot local: cópia consistente do SQLite + export JSON."""
from __future__ import annotations

import json
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from app import config
from app.database.session import SessionLocal, get_engine
from app.sync.export import export_catalog


def stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def snapshot_dir(base: Path | None = None) -> Path:
    root = base or (Path(config.BASE_DIR) / "data" / "backups")
    root.mkdir(parents=True, exist_ok=True)
    return root


def copy_sqlite(dest: Path, db_path: str | None = None) -> Path:
    """Cópia online-safe via sqlite3.backup."""
    src_path = Path(db_path or config.DB_PATH)
    if not src_path.exists():
        raise FileNotFoundError(f"DB_PATH não existe: {src_path}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(str(src_path))
    try:
        dst = sqlite3.connect(str(dest))
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()
    return dest


def write_json_export(dest: Path) -> Path:
    from app.database.session import init

    get_engine()
    session = SessionLocal()
    try:
        init(session)
        payload = export_catalog(session, include_kv=True)
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return dest


def prune_local_backups(root: Path, *, keep: int | None = None) -> list[str]:
    """Mantém as `keep` pastas mais recentes em `root`; apaga o resto."""
    keep_n = keep if keep is not None else config.BACKUP_RETAIN_COUNT
    keep_n = max(1, int(keep_n))
    dirs = sorted(
        (p for p in root.iterdir() if p.is_dir()),
        key=lambda p: p.name,
        reverse=True,
    )
    removed: list[str] = []
    for old in dirs[keep_n:]:
        shutil.rmtree(old)
        removed.append(old.name)
    return removed


def create_local_snapshot(*, out_root: Path | None = None) -> dict:
    """Cria pasta `backups/<stamp>/` com ofertas.db + catalog.json."""
    ts = stamp()
    root = snapshot_dir(out_root)
    folder = root / ts
    folder.mkdir(parents=True, exist_ok=True)
    db_file = copy_sqlite(folder / "ofertas.db")
    json_file = write_json_export(folder / "catalog.json")
    meta = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "stamp": ts,
        "sqlite": str(db_file),
        "json": str(json_file),
        "sqlite_bytes": db_file.stat().st_size,
        "json_bytes": json_file.stat().st_size,
    }
    (folder / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    meta["pruned"] = prune_local_backups(root)
    return meta
