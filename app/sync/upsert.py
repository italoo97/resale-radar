"""Upsert de linhas no destino remoto (Postgres ou SQLite de teste)."""
from __future__ import annotations

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.database.models import Deal, Kv, Listing, PriceHistory, ProductClass, Variation

BATCH_SIZE = 500

_TABLES = (
    ("product_classes", ProductClass, ("id",)),
    ("variations", Variation, ("id",)),
    ("listings", Listing, ("id",)),
    ("price_history", PriceHistory, ("id",)),
    ("deals", Deal, ("id",)),
    ("kv", Kv, ("key",)),
)


def _chunks(rows: list[dict], size: int):
    for i in range(0, len(rows), size):
        yield rows[i : i + size]


def _upsert_pg(session: Session, model, rows: list[dict], pk: tuple[str, ...]) -> int:
    if not rows:
        return 0
    table = model.__table__
    update_cols = [c.name for c in table.columns if c.name not in pk]
    total = 0
    for chunk in _chunks(rows, BATCH_SIZE):
        stmt = pg_insert(table).values(chunk)
        if update_cols:
            stmt = stmt.on_conflict_do_update(
                index_elements=list(pk),
                set_={col: stmt.excluded[col] for col in update_cols},
            )
        else:
            stmt = stmt.on_conflict_do_nothing(index_elements=list(pk))
        session.execute(stmt)
        total += len(chunk)
    return total


def _upsert_merge(session: Session, model, rows: list[dict]) -> int:
    for chunk in _chunks(rows, BATCH_SIZE):
        for row in chunk:
            session.merge(model(**row))
    return len(rows)


def upsert_payload(session: Session, payload: dict[str, list[dict]]) -> dict[str, int]:
    """Aplica o snapshot no remoto preservando PKs locais."""
    dialect = session.get_bind().dialect.name
    counts: dict[str, int] = {}
    for name, model, pk in _TABLES:
        rows = payload.get(name) or []
        if dialect == "postgresql":
            counts[name] = _upsert_pg(session, model, rows, pk)
        else:
            counts[name] = _upsert_merge(session, model, rows)
    session.flush()
    return counts
