"""Legado: carregar `config/sites.yaml` (fixtures / override manual)."""
from __future__ import annotations

import yaml

from app import config


def load_sites(path: str | None = None) -> list[dict]:
    with open(path or config.SITES_FILE, encoding="utf-8") as f:
        return yaml.safe_load(f).get("sites", []) or []
