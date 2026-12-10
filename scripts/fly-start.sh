#!/bin/sh
# Fly: um machine — API (webhook hunt) + worker (backup periódico).
# Roda como uid 1000 (USER app). Volume ofertas_data deve ser gravável por 1000.
set -eu
mkdir -p /app/data
python -m app.cli worker &
exec uvicorn app.api:app --host 0.0.0.0 --port 8000
