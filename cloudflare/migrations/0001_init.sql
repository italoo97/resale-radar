-- D1 mínimo (ops): kv, cycle_locks, deals_recent.
-- Histórico canônico permanece no Supabase — ver docs/SUPABASE.md / ADR 001.

CREATE TABLE IF NOT EXISTS kv (
  key TEXT PRIMARY KEY NOT NULL,
  value TEXT
);

CREATE TABLE IF NOT EXISTS cycle_locks (
  id TEXT PRIMARY KEY NOT NULL,
  locked_at TEXT NOT NULL,
  holder TEXT
);

CREATE TABLE IF NOT EXISTS deals_recent (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  listing_id INTEGER NOT NULL,
  buy_price REAL NOT NULL,
  alerted INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_deals_recent_created
  ON deals_recent (created_at);

CREATE INDEX IF NOT EXISTS ix_deals_recent_listing
  ON deals_recent (listing_id, created_at);
