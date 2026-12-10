"""Alembic env — respeita URL já setada pelo caller; senão remoto ou SQLite."""
from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.database.models import Base
from app.database.session import database_url, remote_database_url

config = context.config
if config.config_file_name is not None:
    # Evita silenciar loggers da app (ex.: telegram) após upgrade_to_head/init.
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata

# Placeholder do alembic.ini. Se _alembic_cfg / CLI já definiu outra URL, não sobrescrever
# (senão init local com DATABASE_URL setado migrava o Postgres e deixava o SQLite vazio).
_INI_PLACEHOLDER = "sqlite:///data/ofertas.db"
_current = (config.get_main_option("sqlalchemy.url") or "").strip()
if not _current or _current == _INI_PLACEHOLDER:
    config.set_main_option("sqlalchemy.url", remote_database_url() or database_url())


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        future=True,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
