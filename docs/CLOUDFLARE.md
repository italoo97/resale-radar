# Cloudflare — Worker + D1 + R2 + DO + Telegram + API read-only

## Layout

```
cloudflare/
  wrangler.toml
  src/
    index.ts / router.ts
    scheduler/               # Cron mutex → runner
    telegram/                # send + dedupe REALERT_HOURS
    routes/                  # health, deals, products, stats, scheduler, telegram
    supabase/client.ts
  migrations/0001_init.sql   # kv, cycle_locks, deals_recent
```

## Telegram via Worker

Runner formata o HTML e faz `POST /internal/telegram/alert` (HMAC com `RUNNER_WEBHOOK_SECRET`).

| Passo | Onde |
|---|---|
| Payload `{ text, listing_id, buy_price }` | runner (`app/notifications/relay.py`) |
| Dedupe `REALERT_HOURS` | Worker: D1 `deals_recent` + Supabase `deals` |
| `sendMessage` | Worker (`TELEGRAM_TOKEN` / `TELEGRAM_CHAT_ID` secrets) |
| Registro | insert em D1 `deals_recent` |

Mesma regra do SQLite local: só reenvia na janela se o **preço caiu**.

No runner (deploy atual):

```bash
TELEGRAM_WORKER_URL=https://ofertas.italoo97.workers.dev/internal/telegram/alert
```

Sem URL, fallback envia Telegram direto (dev / `test-telegram`).  
Detalhes do deploy live: [DEPLOY-CLOUDFLARE.md](DEPLOY-CLOUDFLARE.md).

```bash
npx wrangler secret put TELEGRAM_TOKEN
npx wrangler secret put TELEGRAM_CHAT_ID
```

## Scheduler (DO + Cron)

Cron `0 * * * *` → DO `CycleScheduler` (mutex) → webhook `POST /internal/run-cycle` no runner.

| Método | Path | Auth |
|---|---|---|
| GET | `/api/scheduler/status` | `X-Token` |
| POST | `/api/scheduler/tick` | `X-Token` |

## API read-only

`/health`, `/api/deals|products|stats`, `/api/products/:id/history` — ver rotas; auth `X-Token`.

## Smoke / health

Rotas `/smoke/*` foram removidas (R2 write sem auth). Use `/health` e os testes locais:

```bash
curl -s https://ofertas.italoo97.workers.dev/health
cd cloudflare && npm test
```

## MCP (Grok + Claude)

O protocolo MCP roda no **runner Python**, não no Worker.  
Grok → `https://ofertas-runner.fly.dev/mcp/` (streamable-http + `PORTAL_TOKEN`); Cursor/Claude → stdio. Ver [MCP.md](MCP.md).

## Backup R2

Snapshot no runner (`app/backup` / `backup-r2`); retenção no Worker (`15 3 * * *`).  
Ver [BACKUP.md](BACKUP.md).
