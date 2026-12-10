# Backup R2 — snapshot SQLite/JSON + restore

## O que roda

| Peça | Papel |
|---|---|
| `app/backup/` | snapshot local + upload S3 → R2 + retenção no runner |
| `python -m app.cli backup-r2` | um backup agora |
| `python -m app.cli worker` | backup a cada `BACKUP_INTERVAL_HOURS` (default 24) |
| Worker Cron `15 3 * * *` | retenção no bucket (`BACKUP_RETAIN_COUNT`) |

Cada snapshot sobe (se R2 configurado):

```
backups/<YYYYMMDDTHHMMSSZ>/
  ofertas.db      # cópia SQLite
  catalog.json    # export class/variation/listing/history/deals/kv
  meta.json
```

Sem credenciais R2, só grava em `data/backups/` local.

## Credenciais (secrets no `.env`, nunca no git)

1. Cloudflare Dashboard → R2 → Manage R2 API Tokens → Create.
2. Permissão Object Read & Write no bucket `ofertas-backups`.

```bash
R2_ACCOUNT_ID=...
R2_ACCESS_KEY_ID=...
R2_SECRET_ACCESS_KEY=...
R2_BUCKET=ofertas-backups
# opcional:
# R2_ENDPOINT=https://<account>.r2.cloudflarestorage.com
BACKUP_RETAIN_COUNT=7
BACKUP_PREFIX=backups
BACKUP_INTERVAL_HOURS=24
```

```bash
pip install boto3   # já em requirements.txt
python -m app.cli backup-r2
```

## Restore

### A) Restaurar SQLite no runner

```bash
# baixe ofertas.db do R2 (dashboard, wrangler, ou aws cli)
aws s3 cp s3://ofertas-backups/backups/<stamp>/ofertas.db ./data/ofertas.db \
  --endpoint-url https://<ACCOUNT_ID>.r2.cloudflarestorage.com

# ou copie de data/backups/<stamp>/ofertas.db
cp data/backups/<stamp>/ofertas.db data/ofertas.db
```

Aponte `DB_PATH` para o arquivo restaurado e rode `python -m app.cli hunt-once` / MCP normalmente.

### B) Restaurar via JSON → banco

Use o `catalog.json` + sync/upsert local (útil se o `.db` corromper):

```python
import json
from pathlib import Path
from app.database.session import get_engine, SessionLocal, upgrade_to_head
from app.sync.upsert import upsert_payload

get_engine(reset=True)
upgrade_to_head()
payload = json.loads(Path("catalog.json").read_text())
s = SessionLocal()
try:
    print(upsert_payload(s, payload))
    s.commit()
finally:
    s.close()
```

Depois `python -m app.cli sync-supabase` se quiser espelhar no Postgres.

### C) Listar / limpar no Worker

```bash
# retenção manual (HMAC se RUNNER_WEBHOOK_SECRET set)
curl -X POST https://<worker>/internal/backup/retain
```

Cron diário já aplica `BACKUP_RETAIN_COUNT` (default 7 stamps).

## Layout código

```
app/backup/
  snapshot.py    # sqlite backup API + JSON
  upload.py      # boto3 → R2
  retention.py   # keep N stamps
  service.py     # run_backup()
cloudflare/src/backup/retention.ts
```
