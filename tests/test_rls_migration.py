"""RLS migration: no-op no SQLite; habilita RLS só em Postgres."""
from __future__ import annotations

import importlib.util
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, text

os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "rls.db")
os.environ.pop("DATABASE_URL", None)

from app import config, database as db  # noqa: E402

config.DATABASE_URL = ""


def _load_rls_module():
    path = Path(__file__).resolve().parents[1] / "alembic/versions/20261210_0002_enable_rls.py"
    spec = importlib.util.spec_from_file_location("rls_mig_20261210_0002", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_rls_migration_is_noop_on_sqlite(tmp_path):
    path = str(tmp_path / "local.db")
    config.DB_PATH = path
    os.environ["DB_PATH"] = path
    db.get_engine(reset=True)
    with db.connect() as session:
        db.init(session)
    eng = create_engine(f"sqlite:///{path}", future=True)
    with eng.connect() as conn:
        ver = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
    assert ver == "20261211_0004"
    eng.dispose()


def test_rls_upgrade_emits_alter_on_postgresql(monkeypatch):
    mod = _load_rls_module()
    executed: list[str] = []

    class FakeOp:
        @staticmethod
        def get_bind():
            return SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))

        @staticmethod
        def execute(sql):
            executed.append(str(sql))

    monkeypatch.setattr(mod, "op", FakeOp)
    mod.upgrade()
    assert len(executed) == len(mod._RLS_TABLES)
    assert all("ENABLE ROW LEVEL SECURITY" in s for s in executed)
    for table in mod._RLS_TABLES:
        assert any(table in s for s in executed)

    executed.clear()

    class SqliteOp(FakeOp):
        @staticmethod
        def get_bind():
            return SimpleNamespace(dialect=SimpleNamespace(name="sqlite"))

    monkeypatch.setattr(mod, "op", SqliteOp)
    mod.upgrade()
    assert executed == []
