# E2E smoke — checklist free-tier

Cadeia alvo:

**MCP register → Cron/DO → runner → Supabase → Telegram → portal/API → MCP `list_deals`**

Script: `python scripts/e2e_smoke.py` (grava `docs/e2e-smoke-last-run.json`).

## Última execução (honesta)

| Step | Status | Nota |
|---|---|---|
| env Telegram | **pass** | token + chat id no `.env` |
| env portal | **pass** | `PORTAL_TOKEN` |
| env Supabase | **pass** | `DATABASE_URL` |
| env Telegram Worker | **skip** | sem `TELEGRAM_WORKER_URL` → send direto no runner |
| env R2 | **skip** | sem API token R2 → só snapshot local |
| MCP register + list_catalog | **pass** | |
| Runner `run_cycle` (item injetado) | **pass** | sem Playwright; sync no ciclo ok |
| Sync SQLite → Supabase | **pass** | upsert counts ok |
| Telegram send | **pass** | direto (não via Worker) |
| FastAPI `/health` + `/api/stats` | **pass** | X-Token |
| MCP `list_deals` | **pass** | |
| Cron/DO no código | **pass** | **deploy live não verificado** |
| Worker API live | **skip** | falta `wrangler deploy` + secrets CF |
| Backup local | **pass** | upload R2 skipped |

**Summary desta máquina:** `pass=11 fail=0 skip=3` (ver JSON).

### O que ainda não é E2E “de verdade”

1. **Cron Cloudflare disparando o runner** — só validado no código/`wrangler` dry-run; precisa deploy + `RUNNER_WEBHOOK_URL` + tunnel.
2. **Worker `/api/*` em produção** — precisa deploy + `SUPABASE_URL` / service role no Wrangler.
3. **Telegram via Worker** — precisa `TELEGRAM_WORKER_URL` + secrets Telegram no Worker.
4. **Playwright em listing real** — smoke usa item injetado (sem Chromium/rede de loja).
5. **R2 upload** — precisa token R2.

## Checklist manual (conta free)

- [ ] `wrangler login` + `d1 create` / `r2 bucket create` + `deploy`
- [ ] Secrets Worker: `PORTAL_TOKEN`, `SUPABASE_*`, `RUNNER_WEBHOOK_*`, `TELEGRAM_*`
- [ ] Runner: tunnel público → `/internal/run-cycle`
- [ ] Cron horário: um tick; segundo tick com lock → `skipped`
- [ ] Portal apontando URL do Worker
- [ ] Grok: MCP `streamable-http`; Cursor: MCP stdio
- [ ] `python scripts/e2e_smoke.py` verde nos passos locais

## Limites free-tier (documentar)

| Serviço | Limite típico free | Impacto neste projeto |
|---|---|---|
| **Cloudflare Workers** | 100k req/dia (aprox.) | API + Cron + Telegram relay |
| **Workers CPU** | dezenas de ms/req | scrape **não** fica no Worker |
| **Cron Triggers** | limitado no free | 1 hunt/h + 1 retenção/dia ok |
| **Durable Objects** | free tier com teto | 1 DO `global` para mutex |
| **D1** | ~5 GB / rows + queries/dia | só ops (`kv`, locks, `deals_recent`) |
| **R2** | 10 GB storage, Class A/B ops | snapshots; retenção 7 |
| **Supabase free** | ~500 MB DB, pausa em idle | canônico; Session pooler `:5432` |
| **Supabase pooler** | conexões limitadas | sync batch pós-ciclo; não abrir pool no Worker |
| **Telegram Bot API** | rate limits generosos p/ 1 chat | dedupe `REALERT_HOURS` evita spam |
| **Oracle Always Free** | 1–4 ARM OCPU / reclaim | Playwright + MCP HTTP + SQLite |
| **Playwright** | CPU/RAM do host | intervalo ≥ 60 min; delays gentis |

**Regra:** histórico longo no Supabase; Worker só borda/ops; browser no host free.

## Fix incluso neste todo

`alembic/env.py` não sobrescreve mais a URL quando o caller pediu SQLite local — com `DATABASE_URL` setado, `init()` local deixava de criar tabelas no cache.
