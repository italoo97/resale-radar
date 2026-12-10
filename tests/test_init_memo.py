"""init() e upgrade_remote_to_head() memoizam por URL."""
from __future__ import annotations

import os
import tempfile

import pytest

os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "memo.db")
os.environ.pop("DATABASE_URL", None)

from app import config, database as db  # noqa: E402
from app.database import session as session_mod  # noqa: E402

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
    yield path
    config.DB_PATH, config.DATABASE_URL = old
    db.get_engine(reset=True)


def test_init_is_noop_on_second_call(local_db, monkeypatch):
    calls: list[str] = []
    real = session_mod.upgrade_to_head

    def wrapped(*a, **k):
        calls.append("upgrade")
        return real(*a, **k)

    monkeypatch.setattr(session_mod, "upgrade_to_head", wrapped)
    with db.connect() as session:
        db.init(session)
        db.init(session)
    assert calls == ["upgrade"]

    db.get_engine(reset=True)
    with db.connect() as session:
        db.init(session)
    assert calls == ["upgrade", "upgrade"]


def test_upgrade_remote_memoized(local_db, tmp_path, monkeypatch):
    remote_url = f"sqlite:///{tmp_path / 'remote.db'}"
    monkeypatch.setattr(config, "DATABASE_URL", remote_url)
    monkeypatch.setattr(session_mod, "remote_database_url", lambda: remote_url)
    db.get_remote_engine(reset=True)

    calls: list[str] = []
    real = session_mod._run_alembic_upgrade

    def wrapped(engine, cfg_url):
        calls.append(cfg_url)
        return real(engine, cfg_url)

    monkeypatch.setattr(session_mod, "_run_alembic_upgrade", wrapped)
    session_mod.upgrade_remote_to_head()
    session_mod.upgrade_remote_to_head()
    assert len(calls) == 1
