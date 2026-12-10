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
      SQLITE[(SQLite cache)]
      RUN --> SQLITE
    end
    SITES["Lojas-alvo"] -->|Playwright| RUN
    SITES -.->|fetch JSON-LD só se HTML estático| WH
    DO -->|webhook assinado| RUN
    RUN -->|upsert| SB[(Supabase<br/>histórico canônico)]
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
| Histórico de preços | **Supabase** | Canônico; portal e MCP leem daqui |
| Cache local do ciclo | SQLite no runner | Como hoje em `data/ofertas.db` |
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
    CAT0["listings enabled<br/>no SQLite"] -->|Playwright| M1
    M2 --> TG0["Telegram"]
    CF0["Tunnel / Pages"] --> API0
```

## O ciclo (`engines.run_cycle`)

1. **Coleta** (`scraping/listings.py` + `scraper.py`): lê **listings `enabled`** do catálogo (SQLite) e abre cada URL num Chromium headless (modo `jsonld` por padrão). `config/sites.yaml` é legado/fixture (`legacy_sites.load_sites`), não a fonte de produto.
   - `jsonld`: lê o `schema.org/Product` da página. Não precisa de seletor.
   - `list`: extrai cards de uma página de listagem via seletores CSS (legado YAML).
   - **Alvo:** se a loja entregar JSON-LD em HTML estático, a coleta pode ir no Worker via `fetch`; caso contrário permanece no Playwright.
2. **Motor 1** (`engines.hunt` + `pricing.is_below_normal`): atualiza o listing (e `price_history` por listing) e marca como candidato se:
   - preço ≤ `target_price` do item, ou
   - preço ≤ média dos últimos `HISTORY_DAYS` × (1 − `DROP_PCT`), com pelo menos `MIN_HISTORY_POINTS` coletas.
3. **Motor 2** (`engines.compare`): para cada candidato, busca em cada marketplace habilitado
   (pelo GTIN/EAN, ou pelo título se não houver GTIN ou a busca vier vazia), filtra anúncios
   equivalentes (`matching.same_product`) e calcula o lucro com a **mediana** dos preços:

   ```
   líquido = mediana × (1 − taxa%) − taxa_fixa
   lucro   = líquido − (compra + frete)
   margem  = lucro / (compra + frete)
   ```
4. **Alerta** (`notifier.py`): manda no Telegram se `margem ≥ MIN_MARGIN_PCT` e `lucro ≥ MIN_PROFIT`.
   Sem nenhum marketplace configurado, manda só a queda de preço.
   O mesmo produto só é alertado de novo dentro de `REALERT_HOURS` se o preço cair mais.

Todo resultado (alertado ou não) vira uma linha em `deals`, para o portal e para calibrar os parâmetros depois. Após o ciclo, `app.sync.sync_to_supabase` faz upsert do catálogo/`price_history`/`deals` no Supabase (`DATABASE_URL`); SQLite (`DB_PATH`) permanece cache local. CLI: `python -m app.cli sync-supabase`.

## Módulos (pacotes)

| Pacote | Responsabilidade | Rede? |
|---|---|---|
| `app/config/` | `.env` / settings | não |
| `app/core/` | `pricing`, `matching` (regras puras) | não |
| `app/database/` | `session` / `repository` / `migrate` / `models` + Alembic | não |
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
    product_classes ||--o{ variations : "tem"
    variations ||--o{ listings : "anunciada em"
    listings ||--o{ price_history : "tem"
    listings ||--o{ deals : "gera"
    variations ||--o{ deals : "ancora"
    product_classes { int id PK
                      text name }
    variations { int id PK
                 int class_id FK
                 text name
                 text gtin }
    listings { int id PK
               int variation_id FK
               text site
               text url UK
               text title
               real target_price
               real last_price
               int enabled }
    price_history { int listing_id FK
                    real price
                    text seen_at }
    deals { int listing_id FK
            int variation_id FK
            real buy_price
            text best_channel
            real market_price
            real profit
            real margin
            text details
            int alerted }
    kv { text key PK
         text value "ex.: token OAuth do ML" }
```

Datas em ISO-8601 UTC (texto). SQL sem recursos específicos do SQLite, salvo `AUTOINCREMENT` e `ON CONFLICT`, que o Postgres (Supabase) também suporta (`SERIAL`/`IDENTITY`).  
Catálogo: [ADR 002](adr/002-catalogo-via-mcp.md). `db.init` migra `products` flat legado → class/variation/listing.

**Onde vive no alvo:** schema canônico no Supabase; SQLite espelha no runner; D1 só kv/locks/índice curto — não substitui `price_history`.  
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
| Supabase = histórico canônico; D1 = ops leve | Séries longas e SQL do portal vs limites do D1 free | Volume mínimo extremo |
| SQLite no runner como cache | Zero ops no ciclo local; sync depois | Vários runners → só Supabase |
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
