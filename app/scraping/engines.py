"""Compat: reexporta hunt / compare / cycle (imports `app.scraping.engines`)."""
from app.scraping.compare import compare, process_candidate
from app.scraping.cycle import run_cycle
from app.scraping.hunt import hunt
from app.scraping.legacy_sites import load_sites
from app.scraping.listings import active_listing_dicts, as_site_jobs

__all__ = [
    "active_listing_dicts",
    "as_site_jobs",
    "compare",
    "hunt",
    "load_sites",
    "process_candidate",
    "run_cycle",
]
