"""Backup periódico SQLite/JSON → Cloudflare R2."""
from app.backup.service import run_backup

__all__ = ["run_backup"]
