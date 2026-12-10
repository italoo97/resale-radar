"""Dependências FastAPI (auth + session)."""
from __future__ import annotations

import secrets

from fastapi import Header, HTTPException

from app import config, database as db


def auth(x_token: str | None = Header(default=None, alias="X-Token")):
    """Auth só via header ``X-Token`` (query ``?token=`` é ignorado de propósito)."""
    expected = (config.PORTAL_TOKEN or "").strip()
    if not expected:
        raise HTTPException(503, "PORTAL_TOKEN não configurado")
    given = (x_token or "").strip()
    # compare_digest exige mesmo tamanho em algumas versões do Python
    if len(given) != len(expected) or not secrets.compare_digest(
        given.encode(), expected.encode()
    ):
        raise HTTPException(401, "token inválido")


def get_session():
    with db.connect() as session:
        db.init(session)
        yield session
