"""Engine / Session SQLAlchemy + bootstrap Alembic."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import create_engine, event, inspect
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app import config

_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ago(hours: float = 0, days: float = 0) -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=hours, days=days)).isoformat(timespec="seconds")


def normalize_database_url(url: str) -> str:
    """Garante driver psycopg e SSL no pooler Supabase.

    - `postgres://` / `postgresql://` → `postgresql+psycopg://`
    - hosts `*.supabase.com` / `*.pooler.supabase.com` sem `sslmode` → `sslmode=require`
    Session pooler (porta 5432) é o recomendado para Alembic/DDL; transaction pooler
    (6543) pode falhar em migrations.
    """
    u = url.strip()
    if u.startswith("postgres://"):
        u = "postgresql+psycopg://" + u[len("postgres://"):]
    elif u.startswith("postgresql://") and "+psycopg" not in u.split("://", 1)[0]:
        u = "postgresql+psycopg://" + u[len("postgresql://"):]
    host = ""
    try:
        after = u.split("://", 1)[1]
        host = after.rsplit("@", 1)[-1].split("/", 1)[0].split(":", 1)[0].lower()
    except IndexError:
        host = ""
    if ("supabase.com" in host or "pooler.supabase" in host) and "sslmode=" not in u:
        u = u + ("&" if "?" in u else "?") + "sslmode=require"
    return u


def database_url(path: str | None = None) -> str:
    """URL SQLAlchemy. Prefere DATABASE_URL; senão sqlite em DB_PATH."""
    if not path and config.DATABASE_URL:
        return normalize_database_url(config.DATABASE_URL)
    db_path = Path(path or config.DB_PATH)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{db_path.resolve()}"


def get_engine(url: str | None = None, *, reset: bool = False) -> Engine:
    global _engine, _SessionLocal
    if reset:
        if _engine is not None:
            _engine.dispose()
        _engine = None
        _SessionLocal = None
    if _engine is None:
        u = url or database_url()
        connect_args = {"check_same_thread": False} if u.startswith("sqlite") else {}
        _engine = create_engine(u, future=True, connect_args=connect_args)
        if u.startswith("sqlite"):
            @event.listens_for(_engine, "connect")
            def _fk(dbapi_conn, _connection_record):  # noqa: ANN001
                dbapi_conn.execute("PRAGMA foreign_keys=ON")
        _SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False, future=True)
    return _engine


def SessionLocal() -> Session:
    get_engine()
    assert _SessionLocal is not None
    return _SessionLocal()


@contextmanager
def connect(path: str | None = None):
    """Context manager de Session (nome legado `connect`)."""
    if path:
        get_engine(database_url(path), reset=True)
    else:
        get_engine()
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _alembic_cfg(url: str | None = None):
    from alembic.config import Config

    root = Path(__file__).resolve().parents[2]
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "alembic"))
    cfg.set_main_option("sqlalchemy.url", url or database_url())
    return cfg


def upgrade_to_head(url: str | None = None) -> None:
    """Aplica migrations Alembic até head (baseline do catálogo)."""
    from alembic import command

    engine = get_engine(url)
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    cfg = _alembic_cfg(str(engine.url))
    if "alembic_version" not in tables and "product_classes" in tables:
        command.stamp(cfg, "head")
    else:
        command.upgrade(cfg, "head")


def init(session: Session | None = None) -> None:
    """Garante schema via Alembic + migração de dados legados."""
    from app.database.migrate import migrate_legacy_products

    upgrade_to_head()
    own = session is None
    if own:
        session = SessionLocal()
    assert session is not None
    try:
        migrate_legacy_products(session)
        if own:
            session.commit()
    except Exception:
        if own:
            session.rollback()
        raise
    finally:
        if own:
            session.close()
