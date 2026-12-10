"""Sync cache local (SQLite) → canônico (Supabase)."""
from app.sync.service import sync_to_supabase

__all__ = ["sync_to_supabase"]
