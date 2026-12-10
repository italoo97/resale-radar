# ADR 001 — Arquitetura híbrida (browser free + Cloudflare + Supabase + MCP)

- **Status:** Aceito
- **Data:** 2026-12-10 (America/Sao_Paulo)
- **Contexto:** Plano SDD `adr-hibrido` (Project Library)

## Contexto

O MVP Python já caça preços com Playwright, compara ML/Shopee, alerta no Telegram e guarda histórico em SQLite, com deploy pensado para Oracle Always Free. O alvo de custo zero pede Cloudflare (Workers, Durable Objects, D1, R2, Cron, Pages), Supabase para histórico e MCP para o Grok. O free tier de Workers não roda Chromium nem jobs longos de scraping.

## Decisão

Adotar arquitetura **híbrida**:

1. **Playwright / Chromium** continua num **host free com browser** (Oracle Always Free Ampere ou equivalente). O runner Python (Motor 1 + Motor 2) não migra para Workers.
2. **Cloudflare** concentra API, orquestração e borda:
   - **Workers** — API read-only do portal, webhooks, MCP HTTP
   - **Durable Objects + Cron** — scheduler/mutex (1 ciclo por vez; substitui APScheduler quando estável)
   - **D1** — kv, tokens, locks e índice leve de deals recentes (não série longa de preços)
   - **R2** — backups (SQLite/export) e HTML bruto opcional
   - **Pages** — front `portal/`
3. **SQLite do runner é a fonte da verdade** (PKs e writes do catálogo/`price_history`/`deals`). **Supabase é réplica de leitura** para portal/API/MCP remoto: sync unidirecional runner → Supabase; ninguém escreve direto no Supabase.
4. **MCP** (stdio e/ou HTTP no Worker) expõe tools mínimas ao Grok/Cursor (`list_deals`, histórico, `run_hunt_once` guarded, `test_telegram`).
5. **Fetch JSON-LD no Worker** só quando a página entregar HTML/JSON-LD estático suficiente. Sites JS-heavy, `mode: list` com seletores ou bloqueio anti-bot → Playwright no host com browser.
6. **Telegram** permanece o canal de alerta (código atual; envio pode migrar para Worker depois).

## Consequências

- Custo zero viável sem fingir que Workers free substitui Chromium.
- Dois runtimes para operar (runner + CF); o Durable Object amarra o ciclo.
- Sync runner → Supabase vira passo explícito do plano SDD.
- D1 não compete com Supabase no histórico; papéis separados evitam limite de rows/queries no free D1.
- Revisar se Browser Rendering pago da CF ou outro host free falhar; scraping 100% em Workers continua fora de escopo.

## Não-decisões (agora)

- Credenciais, schema Supabase, wrangler, código de sync, MCP e deploy — todos todos seguintes do plano; este ADR só trava o desenho.
