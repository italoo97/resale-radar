"""Dependências FastAPI (auth + session)."""
from __future__ import annotations

import secrets

from fastapi import Header, HTTPException, Query
from sqlalchemy.orm import Session

from app import config, database as db


def auth(x_token: str | None = Header(default=None), token: str | None = Query(default=None)):
    expected = (config.PORTAL_TOKEN or "").strip()
    if not expected:
        raise HTTPException(503, "PORTAL_TOKEN não configurado")
    given = (x_token or token or "").encode()
    if not secrets.compare_digest(given, expected.encode()):
        raise HTTPException(401, "token inválido")


def get_session():
    with db.connect() as session:
        db.init(session)
        yield session
