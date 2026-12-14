#!/bin/sh
# Root entrypoint: fix Fly volume ownership, then drop to uid 1000 (app).
# Volume files created as root (first boot / ssh) otherwise make SQLite readonly.
set -eu
mkdir -p /app/data
if [ "$(id -u)" -eq 0 ]; then
  chown -R app:app /app/data
  # setpriv não troca o HOME: com HOME=/root o libpq (sslmode=require) tenta ler
  # /root/.postgresql/postgresql.crt, leva "permissão negada" e o sync do Supabase falha.
  export HOME=/home/app
  exec setpriv --reuid=1000 --regid=1000 --init-groups -- "$@"
fi
exec "$@"
