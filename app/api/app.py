"""API do portal. Rode: uvicorn app.api:app --host 0.0.0.0 --port 8000"""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import config
from app.api.routes import deals, health, products, stats, webhook

app = FastAPI(title="Portal de Ofertas")
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
app.include_router(health.router)
app.include_router(deals.router)
app.include_router(products.router)
app.include_router(stats.router)
app.include_router(webhook.router)
