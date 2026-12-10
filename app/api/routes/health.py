from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse

router = APIRouter()
PORTAL = Path(__file__).resolve().parents[3] / "portal" / "index.html"


@router.get("/health")
def health():
    return {"ok": True}


@router.get("/")
def portal():
    return FileResponse(PORTAL)
