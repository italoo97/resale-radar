"""Engine / Session SQLAlchemy + bootstrap Alembic.

Runner usa sempre SQLite (`DB_PATH`) como cache local.
`DATABASE_URL` (Supabase) é destino remoto de sync / Alembic remoto.
"""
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
_remote_engine: Engine | None = None
_RemoteSessionLocal: sessionmaker[Session] | None = None
_inited_urls: set[str] = set()
_remote_upgraded_urls: set[str] = set()


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ahead(minutes: float = 0) -> str:
    return (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat(timespec="seconds")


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
    """URL do cache local (sempre SQLite em DB_PATH)."""
    db_path = Path(path or config.DB_PATH)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{db_path.resolve()}"


def remote_database_url() -> str | None:
    """URL do canônico (Supabase). None se `DATABASE_URL` vazio."""
    if not config.DATABASE_URL:
        return None
    return normalize_database_url(config.DATABASE_URL)


def _make_engine(url: str) -> Engine:
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    engine = create_engine(url, future=True, connect_args=connect_args)
    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _fk(dbapi_conn, _connection_record):  # noqa: ANN001
            # WAL: leitores (API/MCP) não bloqueiam o escritor (ciclo).
            # busy_timeout: escritores concorrentes esperam em vez de "database is locked".
            dbapi_conn.execute("PRAGMA foreign_keys=ON")
            dbapi_conn.execute("PRAGMA busy_timeout=5000")
            if ":memory:" not in url:
                dbapi_conn.execute("PRAGMA journal_mode=WAL")

    return engine


def get_engine(url: str | None = None, *, reset: bool = False) -> Engine:
    """Engine do cache local (SQLite)."""
    global _engine, _SessionLocal
    if reset:
        if _engine is not None:
            _engine.dispose()
        _engine = None
        _SessionLocal = None
        _inited_urls.clear()
    if _engine is None:
        _engine = _make_engine(url or database_url())
        _SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False, future=True)
    return _engine


def get_remote_engine(*, reset: bool = False) -> Engine | None:
    """Engine remoto (Supabase). None se não configurado."""
    global _remote_engine, _RemoteSessionLocal
    if reset:
        if _remote_engine is not None:
            _remote_engine.dispose()
        _remote_engine = None
        _RemoteSessionLocal = None
        _remote_upgraded_urls.clear()
    remote = remote_database_url()
    if not remote:
        return None
    if _remote_engine is None:
        _remote_engine = _make_engine(remote)
        _RemoteSessionLocal = sessionmaker(
            bind=_remote_engine, autoflush=False, autocommit=False, future=True,
        )
    return _remote_engine


def SessionLocal() -> Session:
    get_engine()
    assert _SessionLocal is not None
    return _SessionLocal()


def RemoteSessionLocal() -> Session:
    eng = get_remote_engine()
    if eng is None or _RemoteSessionLocal is None:
        raise RuntimeError("DATABASE_URL não configurado (Supabase remoto)")
    return _RemoteSessionLocal()


@contextmanager
def connect(path: str | None = None):
    """Context manager de Session local (nome legado `connect`)."""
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


@contextmanager
def remote_connect():
    """Context manager de Session remota (Supabase)."""
    get_remote_engine()
    session = RemoteSessionLocal()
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
    cfg.set_main_option("sqlalchemy.url", url or remote_database_url() or database_url())
    return cfg


def _run_alembic_upgrade(engine: Engine, cfg_url: str) -> None:
    from alembic import command

    insp = inspect(engine)
    tables = set(insp.get_table_names())
    cfg = _alembic_cfg(cfg_url)
    if "alembic_version" not in tables and "product_classes" in tables:
        # Catálogo legado sem version table: marca só a baseline e aplica o restante.
        command.stamp(cfg, "20261210_0001")
        command.upgrade(cfg, "head")
    else:
        command.upgrade(cfg, "head")


def upgrade_to_head(url: str | None = None) -> None:
    """Aplica migrations Alembic no cache local (SQLite)."""
    engine = get_engine(url) if url else get_engine()
    _run_alembic_upgrade(engine, url or database_url())


def upgrade_remote_to_head() -> None:
    """Aplica migrations no remoto (DATABASE_URL / Supabase). No-op se já rodou nesta URL."""
    remote = remote_database_url()
    if not remote:
        raise RuntimeError("DATABASE_URL não configurado")
    if remote in _remote_upgraded_urls:
        return
    engine = get_remote_engine()
    assert engine is not None
    _run_alembic_upgrade(engine, remote)
    _remote_upgraded_urls.add(remote)


def init(session: Session | None = None) -> None:
    """Garante schema local via Alembic.

    Memoiza por URL do engine: chamadas seguintes na mesma URL são no-op.
    `get_engine(reset=True)` limpa a memória (testes com DB temporário).
    """
    url = str(get_engine().url)
    if url in _inited_urls:
        return

    upgrade_to_head()
    _inited_urls.add(url)
    # session arg kept for call-site compatibility; schema is engine-wide
    _ = session
