"""Compat: reexporta hunt / compare / cycle (imports `app.scraping.engines`)."""
from app.scraping.compare import compare, process_candidate, search_query
from app.scraping.cycle import load_sites, run_cycle
from app.scraping.hunt import hunt
from app.marketplaces import all_marketplaces  # usado em testes via monkeypatch

__all__ = [
    "hunt",
    "compare",
    "process_candidate",
    "search_query",
    "load_sites",
    "run_cycle",
    "all_marketplaces",
]
