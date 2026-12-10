# Cloudflare — Worker + D1 + R2 + DO + API read-only

## Layout

```
cloudflare/
  wrangler.toml
  package.json
  .dev.vars.example
  src/
    index.ts              # entry
    router.ts             # roteamento
    auth.ts               # X-Token
    env.ts / http.ts
    supabase/client.ts    # PostgREST
    routes/               # health, deals, products, history, stats
    scheduler.ts          # DO stub
  migrations/0001_init.sql
```

## API read-only (Supabase)

Lê o canônico via **PostgREST** (`SUPABASE_URL` + `SUPABASE_SERVICE_ROLE_KEY`).  
Não usa `DATABASE_URL` do Python (pooler) — secrets só em Wrangler / `.dev.vars`.

| Método | Path | Auth | Fonte |
|---|---|---|---|
| GET | `/health` | não | status + bindings |
| GET | `/api/deals` | `X-Token` | `deals` (+ listing/variation/class) |
| GET | `/api/products` | `X-Token` | `listings` |
| GET | `/api/products/:id/history` | `X-Token` | `price_history` |
| GET | `/api/stats` | `X-Token` | contagens |

Espelha a API FastAPI local (`app/api/routes/*`) para o portal apontar ao Worker.

### Auth

Header `X-Token` ou query `?token=` — mesmo contrato de `PORTAL_TOKEN` do Python.  
Sem `PORTAL_TOKEN` configurado, a API fica aberta (só para dev local).

### Secrets

```bash
cp .dev.vars.example .dev.vars   # local
npx wrangler secret put PORTAL_TOKEN
npx wrangler secret put SUPABASE_URL
npx wrangler secret put SUPABASE_SERVICE_ROLE_KEY
```

`SUPABASE_URL` = `https://<project-ref>.supabase.co` (Settings → API).  
Service role: uso pessoal / free-tier; não exponha no front.

## Bindings ops

| Binding | Tipo | Papel |
|---|---|---|
| `DB` | D1 `ofertas-ops` | kv / locks / deals_recent |
| `BACKUP` | R2 | backups futuros |
| `SCHEDULER` | DO `CycleScheduler` | mutex/cron futuro |

## Smoke

```bash
cd cloudflare
npm install
npm run smoke                 # D1 local + deploy --dry-run
node --test test/auth.test.mjs
npx wrangler dev              # /health, /api/* com .dev.vars
```

## Portal

No campo URL da API do `portal/`, use a URL do Worker (`*.workers.dev` ou custom) e o mesmo `PORTAL_TOKEN`.

## Fora de escopo (todos seguintes)

- Cron + webhook do runner (`do-scheduler`)
- Telegram / MCP no Worker
- Sync runner → Supabase (já no Python: `app/sync`)
