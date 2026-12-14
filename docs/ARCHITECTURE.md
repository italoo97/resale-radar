# Arquitetura

Documento de arquitetura do MVP e do **alvo híbrido** (ver [ADR 001](adr/001-arquitetura-hibrida.md)).  
O hunt é agendado só pelo **Cron + Durable Object** (webhook no runner). O `worker` local (APScheduler) fica só com backup periódico; `hunt-once` permanece para disparo manual.

## Visão geral — alvo híbrido

```mermaid
flowchart LR
    subgraph CF["Cloudflare free"]
      CRON["Cron"] --> DO["Durable Object<br/>scheduler / mutex"]
      DO -->|dispara ciclo| WH["Worker"]
      WH --> API["API read-only"]
      WH --> MCP["MCP HTTP"]
      WH --> D1[(D1<br/>kv / locks)]
      WH --> R2[(R2<br/>backups)]
      PAGES["Pages<br/>portal/"] --> API
    end
    subgraph HOST["Host free com browser<br/>Oracle Always Free ou equiv."]
      RUN["runner Python<br/>Playwright + Motor 1/2"]
      SQLITE[(SQLite verdade)]
      RUN --> SQLITE
    end
    SITES["Lojas-alvo"] -->|Playwright| RUN
    SITES -.->|fetch JSON-LD só se HTML estático| WH
    DO -->|webhook assinado| RUN
    RUN -->|upsert (réplica)| SB[(Supabase<br/>leitura)]
    API --> SB
    MCP --> SB
    RUN -->|alerta| TG["Telegram"]
    WH -.->|alerta opcional| TG
    YOU(("você / Grok")) --> PAGES
    YOU --> MCP
    TG --> YOU
```

| Peça | Onde | Papel |
|---|---|---|
| Scraper browser (Playwright) | Host free com Chromium | Motor 1 / `mode: list` / páginas JS |
| Fetch JSON-LD | Worker (opcional) | Só HTML/JSON-LD estático suficiente |
| Scheduler / mutex | Durable Object + Cron | 1 ciclo por vez; APScheduler local só backup |
| Ops leve | D1 | kv, tokens, locks, deals recentes |
| Fonte da verdade | **SQLite no runner** | PKs e writes; catálogo/`price_history`/`deals` |
| Réplica de leitura | **Supabase** | Portal/API/MCP leem daqui; sync unidirecional |
| Backups / HTML bruto | R2 | Snapshot SQLite ou export |
| API + portal | Worker + Pages | Substitui uvicorn exposto |
| Agente | MCP | Tools para Grok/Cursor |
| Alertas | Telegram | Mantido |

**Runner na VM:** Docker Compose — `worker` (APScheduler **só backup**) + `api` (FastAPI, webhook `/internal/run-cycle`) compartilhando `./data`; hunt via Cron+DO. Ver diagrama abaixo.

```mermaid
flowchart LR
    subgraph VM["VM — runner"]
        W["worker<br/>backup only"] --> R2L["snapshot local/R2"]
        WH0["webhook run-cycle"] --> M1["Motor 1"]
        M1 -->|candidatos| M2["Motor 2"]
        M1 & M2 --> DB[(SQLite)]
        API0["api FastAPI"] --> DB
    end
    CAT0["variações ativas<br/>no SQLite"] -->|Playwright| M1
    M2 --> TG0["Telegram"]
    CF0["Tunnel / Pages"] --> API0
```

## Fila de verificação

Cada variação tem `next_check_at`. O Cron do Worker chama o runner **a cada 5 minutos**; cada chamada roda um **lote** (`CHECK_BATCH_SIZE`, padrão 25) num processo filho com tempo máximo (`CYCLE_TIMEOUT_MIN`, padrão 15; passou disso, o processo e o Chromium são mortos).

- Ordem do lote: variações **nunca verificadas** primeiro (cadastro novo = verificação em até ~5 min), depois as mais atrasadas.
- Sucesso: próxima checagem em `CHECK_INTERVAL_MIN` (60). Erro: backoff 2x, 4x, 8x, 16x (máx. 24 h); com `MAX_FAILURES` erros seguidos a variação é desligada.
- Capacidade: `CHECK_BATCH_SIZE × 12` checagens por hora (300 no padrão). `get_queue_status` (MCP) mostra atrasadas, falhando e o tempo para zerar a fila.
- Cadastro em lote: `bulk_register_variations` (até 50 por chamada, resultado por item).

## O ciclo de um lote (`run_cycle`)

1. **Coleta** (`scraping/listings.py` + `scraper.py`): lê as **variações ativas** do catálogo (SQLite) e abre cada URL num Chromium headless (modo `jsonld` por padrão). `config/sites.yaml` é legado/fixture (`legacy_sites.load_sites`), não a fonte de produto.
   - `jsonld`: lê o `schema.org/Product` da página. Não precisa de seletor.
   - `list`: extrai cards de uma página de listagem via seletores CSS (legado YAML).
   - **Alvo:** se a loja entregar JSON-LD em HTML estático, a coleta pode ir no Worker via `fetch`; caso contrário permanece no Playwright.
2. **Motor 1** (`scraping.hunt` + `pricing.assess_price`): grava o preço em `price_history`, atualiza o último preço da variação e decide se o preço é **baixo de verdade**:
   - `target_price`: preço ≤ preço-alvo da variação;
   - `historic_low` / `below_normal`: preço ≤ **mediana** dos últimos `HISTORY_DAYS` (90) × (1 − `DROP_PCT`), com pelo menos `MIN_HISTORY_POINTS` coletas. A mediana não é puxada por um aumento artificial antes da "promoção";
   - `below_market`: preço ≤ mediana do último preço da **mesma variação em outras lojas** (mesmo GTIN, ou mesmo nome de variação no produto) × (1 − `DROP_PCT`);
   - **promoção falsa** (caiu forte vs o último preço, mas continua no normal) não vira deal; fica no log e no `get_price_history`.
   Falha de coleta conta em `consecutive_failures`; com `MAX_FAILURES` erros seguidos a variação é desligada.
3. **Motor 2** (`scraping.compare`): para cada candidato, busca em cada marketplace habilitado
   (pelo GTIN/EAN, ou pelo título se não houver GTIN ou a busca vier vazia), filtra anúncios
   equivalentes (`matching.same_product`) e calcula o lucro com a **mediana** dos preços:

   ```
   líquido = mediana × (1 − taxa%) − taxa_fixa
   lucro   = líquido − (compra + frete)
   margem  = lucro / (compra + frete)
   ```
4. **Alerta** (`notifier.py`): manda no Telegram se `margem ≥ MIN_MARGIN_PCT` e `lucro ≥ MIN_PROFIT`.
   Sem nenhum marketplace configurado, manda só a queda de preço. A mensagem traz o preço normal, a mínima e o valor em outras lojas.
   O deal é gravado `pending` e só vira `sent` depois do envio confirmado (`failed` tenta de novo no próximo ciclo).
   A mesma variação só é alertada de novo dentro de `REALERT_HOURS` se o preço cair mais.

Todo resultado (alertado ou não) vira uma linha em `deals`, para o portal e para calibrar os parâmetros depois. O **SQLite do runner é a fonte da verdade**; após o ciclo, `app.sync.sync_to_supabase` espelha catálogo/`price_history`/`deals` no Supabase (`DATABASE_URL`) só como **réplica de leitura** (PKs vêm do SQLite; ninguém escreve direto no Supabase). CLI: `python -m app.cli sync-supabase`.

## Módulos (pacotes)

| Pacote | Responsabilidade | Rede? |
|---|---|---|
| `app/config/` | `.env` / settings | não |
| `app/core/` | `pricing`, `matching` (regras puras) | não |
| `app/database/` | `session` / `repository` / `models` + Alembic | não |
| `app/sync/` | upsert SQLite → Supabase (`export` / `upsert` / `service`) | sim (Postgres) |
| `app/scraping/` | `listings`, `browser`, `jsonld`, `list_mode`, `hunt`, `compare`, `cycle`, `legacy_sites` | sim |
| `app/marketplaces/` | ML, Shopee (`enabled` / `search`) | sim |
| `app/notifications/` | Telegram | sim |
| `app/api/` | FastAPI + `routes/` (deals, products, stats, health) | não |
| `app/mcp/` | stdio + streamable-http; `tools/` + `service` + `ops` | via DB / hunt |
| `app/cli.py` | `worker` (backup), `hunt-once` (manual), `ml-auth`, testes | — |

Entrypoints: `python -m app.cli …`, `python -m app.mcp`, `uvicorn app.api:app`.

As regras de negócio (`core`) não acessam rede nem banco, por isso os testes cobrem elas sem mocks.

## Modelo de dados

```mermaid
erDiagram
    products ||--o{ variations : "tem"
    variations ||--o{ price_history : "coletas"
    variations ||--o{ deals : "gera"
    deals ||--o{ market_quotes : "revenda"
    products { int id PK
               text name
               text name_norm UK "sem acento/caixa"
               text archived_at }
    variations { int id PK
                 int product_id FK
                 text name "ex.: 128GB Preto"
                 text gtin
                 text store "host da URL"
                 text url UK
                 int target_price_cents
                 int last_price_cents
                 text last_status "never|ok|out_of_stock|error"
                 int consecutive_failures
                 bool enabled
                 text archived_at }
    price_history { int variation_id FK
                    int price_cents
                    bool in_stock
                    timestamptz seen_at }
    deals { int variation_id FK
            int buy_price_cents
            text reason_code
            int normal_price_cents "mediana da janela"
            int min_price_cents
            int market_price_cents "outras lojas"
            text alert_status "skipped|pending|sent|failed" }
    market_quotes { int deal_id FK
                    text channel
                    int median_price_cents
                    int profit_cents
                    int margin_bp }
    kv { text key PK
         text value "token do ML, watermarks do sync (nunca sincronizado)" }
```

Dinheiro em **centavos** (`INTEGER`); a API e o MCP falam em reais. Datas ISO-8601 UTC: texto no SQLite, `timestamptz` no Postgres. Nada é apagado: `archived_at` tira do monitoramento sem perder histórico. Modelo detalhado: [SDD-001](sdd/SDD-001-dados-e-mcp.md).
Catálogo: [ADR 002](adr/002-catalogo-via-mcp.md).

**Onde vive:** SQLite no runner = verdade; Supabase = réplica de leitura; D1 só kv/locks/índice curto — não substitui `price_history`.  
Conexão / Alembic / quirks do Session pooler: [SUPABASE.md](SUPABASE.md).  
Cloudflare Worker: [CLOUDFLARE.md](CLOUDFLARE.md) — API, Cron/DO, Telegram, retenção R2. Backup: [BACKUP.md](BACKUP.md). E2E: [E2E-SMOKE.md](E2E-SMOKE.md).

## Adicionar um marketplace

1. Crie `app/marketplaces/<canal>.py` com uma classe que herda `Marketplace` e define `name`, `fee_pct`, `fixed_fee`, `enabled()` e `search(query, limit) -> list[Listing]`.
2. Inclua a classe em `all_marketplaces()` em `app/marketplaces/__init__.py`.
3. Adicione as variáveis no `config.py` e no `.env.example`.

## Decisões

| Decisão | Por quê | Quando rever |
|---|---|---|
| Híbrido: Playwright no host free; CF para API/orquestração | Workers free não roda Chromium nem jobs longos — [ADR 001](adr/001-arquitetura-hibrida.md) | Browser Rendering pago ou host free inviável |
| Fetch JSON-LD no Worker só se HTML estático bastar | Evita falso “100% no CF” em lojas JS/anti-bot | Site a site, após smoke |
| SQLite = verdade; Supabase = réplica de leitura; D1 = ops leve | Writes no runner; portal lê PostgREST; D1 free limitado | Vários runners → decidir líder / PKs |
| DO + Cron agenda o hunt; APScheduler só backup | Um agendador de ciclo (ADR 001); backup local separado | — |
| R2 para backup | 10 GB free; restore simples | — |
| MCP para Grok/Cursor | Agente usa deals/histórico sem UI | — |
| Mediana dos anúncios | outlier não distorce | — |
| Telegram | grátis, sem aprovação | — |
| Token único no portal | uso pessoal | mais usuários → Cloudflare Access |

## Segurança

- `.env` nunca vai para o git (`.gitignore`) nem para a imagem (`.dockerignore`).
- A API atual escuta só em `127.0.0.1`; acesso externo só pelo Tunnel. No alvo, a API pública é o Worker com o mesmo token (`X-Token`).
- A API é somente leitura (`GET`).
- Token comparado em tempo constante (`secrets.compare_digest`).
- Prefira o header `X-Token` ao `?token=`, que fica em logs de proxy.
- Disparo do runner pelo DO deve usar webhook assinado / secret; MCP `run_hunt_once` gated.
