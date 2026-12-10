# Cloudflare — Worker + D1 + R2 + DO scheduler + API read-only

## Layout

```
cloudflare/
  wrangler.toml              # Cron horário + bindings
  src/
    index.ts                 # fetch + scheduled → DO
    router.ts
    scheduler/               # CycleScheduler (lock, webhook, hmac)
    routes/                  # health, deals, products, stats, scheduler
    supabase/client.ts
  migrations/0001_init.sql
```

## Scheduler (DO + Cron)

| Peça | Papel |
|---|---|
| Cron `0 * * * *` | dispara `scheduled()` 1x/hora |
| DO `CycleScheduler` (nome `global`) | mutex com TTL (`LOCK_TTL_SECONDS`, default 3300) |
| Webhook assinado | `POST RUNNER_WEBHOOK_URL` com `X-Ofertas-Signature` |
| Runner | `POST /internal/run-cycle` (FastAPI) verifica HMAC e roda `run_cycle` |

Se o lock estiver ativo, o tick responde `{ skipped: true, reason: "lock_held" }` — **no máximo 1 ciclo por vez**.

### Endpoints do scheduler

| Método | Path | Auth |
|---|---|---|
| GET | `/api/scheduler/status` | `X-Token` |
| POST | `/api/scheduler/tick` | `X-Token` (manual) |

### Secrets

```bash
npx wrangler secret put RUNNER_WEBHOOK_URL      # https://…/internal/run-cycle
npx wrangler secret put RUNNER_WEBHOOK_SECRET   # = RUNNER_WEBHOOK_SECRET do .env do runner
```

APScheduler no `python -m app.cli worker` pode ficar até o Cron/DO estar estável em produção.

## API read-only (Supabase)

| Método | Path | Auth |
|---|---|---|
| GET | `/health` | não |
| GET | `/api/deals` | `X-Token` |
| GET | `/api/products` | `X-Token` |
| GET | `/api/products/:id/history` | `X-Token` |
| GET | `/api/stats` | `X-Token` |

Secrets: `PORTAL_TOKEN`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` (ver `.dev.vars.example`).

## Smoke

```bash
cd cloudflare
npm run smoke
node --test test/*.test.mjs
```

## Fora de escopo (todos seguintes)

- Telegram via Worker (`telegram-no-worker`)
- MCP HTTP (`mcp-grok-remote`)
- Backup R2 (`r2-backup`)
