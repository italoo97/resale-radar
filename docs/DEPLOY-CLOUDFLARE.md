# Deploy Cloudflare — ofertas (live)

## URLs (esta conta)

| Recurso | URL / id |
|---|---|
| Worker | **https://ofertas.italoo97.workers.dev** |
| Health | https://ofertas.italoo97.workers.dev/health |
| API (X-Token) | https://ofertas.italoo97.workers.dev/api/stats |
| Telegram relay | https://ofertas.italoo97.workers.dev/internal/telegram/alert |
| Scheduler tick | `POST` https://ofertas.italoo97.workers.dev/api/scheduler/tick |
| D1 | `ofertas-ops` (`06a84338-0a9f-48c6-92ca-444a31b865d0`) |
| R2 | `ofertas-backups` (+ preview) |
| Cron | `0 * * * *` (hunt), `15 3 * * *` (R2 retention) |

## Runner `.env` (obrigatório para alertas via Worker)

```bash
TELEGRAM_WORKER_URL=https://ofertas.italoo97.workers.dev/internal/telegram/alert
RUNNER_WEBHOOK_SECRET=<mesmo secret do Worker>   # gerado/gravado no deploy
```

Portal: URL da API = `https://ofertas.italoo97.workers.dev` + mesmo `PORTAL_TOKEN`.

## Secrets já no Worker

- `PORTAL_TOKEN`
- `TELEGRAM_TOKEN` / `TELEGRAM_CHAT_ID`
- `RUNNER_WEBHOOK_SECRET`
- `SUPABASE_URL`

## Blockers restantes

1. **`SUPABASE_SERVICE_ROLE_KEY`** — ainda não está no `.env`. Sem ele, `/api/*` responde `supabase_not_configured` (health mostra `"supabase": false`).  
   Pegue em Supabase → Settings → API → `service_role`, depois:
   ```bash
   cd cloudflare
   printf '%s' "$SUPABASE_SERVICE_ROLE_KEY" | npx wrangler secret put SUPABASE_SERVICE_ROLE_KEY
   # e no .env do runner (opcional, só se precisar local)
   ```
2. **`RUNNER_WEBHOOK_URL`** — URL pública do runner (`…/internal/run-cycle`) para o Cron/DO disparar hunt. Sem tunnel/Oracle ainda, o Cron não alcança o Mac. Quando tiver:
   ```bash
   printf '%s' 'https://SEU-TUNNEL/internal/run-cycle' | npx wrangler secret put RUNNER_WEBHOOK_URL
   ```

## Comandos úteis

```bash
cd cloudflare
npx wrangler deploy
npx wrangler d1 migrations apply ofertas-ops --remote
npx wrangler secret list
curl -s https://ofertas.italoo97.workers.dev/health
```
