# Cloudflare — scaffold (Worker + D1 + R2 + DO)

Scaffold **sem lógica de negócio**. API read-only, sync, MCP HTTP e scheduler real são todos futuros do plano.

## Layout

```
cloudflare/
  wrangler.toml          # Worker + bindings D1 / R2 / DO
  package.json
  src/index.ts           # hello + /smoke/*
  src/scheduler.ts       # Durable Object stub CycleScheduler
  migrations/0001_init.sql
```

## Bindings

| Binding | Tipo | Nome recurso | Papel |
|---|---|---|---|
| `DB` | D1 | `ofertas-ops` | kv, cycle_locks, deals_recent |
| `BACKUP` | R2 | `ofertas-backups` | backups futuros |
| `SCHEDULER` | DO | `CycleScheduler` | mutex/cron futuro |

`database_id` em `wrangler.toml` é placeholder. Troque após criar o D1 na conta.

## Schema D1 (`migrations/0001_init.sql`)

- `kv` — chave/valor ops (tokens curtos, flags)
- `cycle_locks` — lock de ciclo (complementa o DO)
- `deals_recent` — índice curto de alertas (não substitui Supabase)

Histórico canônico: [SUPABASE.md](SUPABASE.md).

## Smoke local (sem deploy)

```bash
cd cloudflare
npm install
npm run smoke          # migrations --local + deploy --dry-run
npm run d1:local       # só aplica SQL no D1 local
npx wrangler dev       # /health, /smoke/d1, /smoke/do, /smoke/r2
```

## Primeira vez na conta Cloudflare

```bash
npx wrangler login
npx wrangler d1 create ofertas-ops          # cole o database_id no wrangler.toml
npx wrangler r2 bucket create ofertas-backups
npx wrangler d1 migrations apply ofertas-ops --remote
npx wrangler deploy
```

## Fora de escopo (agora)

- API de catálogo / deals (`worker-api-read`)
- Sync runner → Supabase (`sync-sqlite-supabase`)
- Cron + webhook do runner (`do-scheduler`)
- Telegram / MCP no Worker
