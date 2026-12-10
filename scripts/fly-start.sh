#!/bin/sh
# Fly: um machine — API (webhook hunt) + worker (backup periódico).
# Invocado via /fly-entrypoint.sh (root → chown /app/data → uid 1000).
set -eu
mkdir -p /app/data
python -m app.cli worker &
exec uvicorn app.api:app --host 0.0.0.0 --port 8000 \
  --proxy-headers --forwarded-allow-ips='*'
