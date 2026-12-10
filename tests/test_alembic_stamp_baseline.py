"""Legado sem alembic_version: stamp baseline depois upgrade head aplica 0002."""
from __future__ import annotations

import os
import tempfile

from sqlalchemy import create_engine, inspect, text

os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "stamp.db")
os.environ.pop("DATABASE_URL", None)

from app import config  # noqa: E402
from app.database import models, session as session_mod  # noqa: E402

config.DATABASE_URL = ""


def test_stamp_baseline_then_upgrade_applies_rls_revision(tmp_path):
    path = tmp_path / "legacy.db"
    url = f"sqlite:///{path}"
    engine = create_engine(url, future=True)
    models.Base.metadata.create_all(engine)
    assert "product_classes" in inspect(engine).get_table_names()
    assert "alembic_version" not in inspect(engine).get_table_names()

    session_mod._run_alembic_upgrade(engine, url)

    with engine.connect() as conn:
        ver = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
    assert ver == "20261210_0002"
    engine.dispose()
