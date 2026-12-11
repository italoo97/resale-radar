# SDD-001 — Modelo de dados v2 e contrato MCP

| | |
|---|---|
| Status | Em execução: Fases 0, 1 e 2 implementadas (ver §0) |
| Data | 2026-12-10 |
| Escopo | SQLite (fonte da verdade), réplica Supabase, Worker (leitura), MCP |
| Fora do escopo | Code Mode (§6.4), troca de banco, multiusuário |

## 0. Status de execução (2026-12-11)

| Fase | Situação |
|---|---|
| 0: hotfix de segurança e integridade | ✅ S1, S2, S3, I1–I6 (`feat/sdd-001-fase0`) |
| 1: contrato MCP | ✅ `outputSchema`, `ToolError` com código, annotations, idempotência, paginação, `format=json\|toon\|csv` |
| 2: schema v2 | ✅ migração `20261211_0003` com cópia de dados; réplica Supabase recriada no próximo sync |
| 3: OAuth persistente + `audit_log` | ✅ migração `20261211_0004`: clientes e tokens no SQLite (só hash, rotação, revogação por concessão), `audit_log` com diff |
| 4: backup cifrado, role read-only no Worker | pendente |

**Decisões do dono que mudaram a §4:**
- **D1 → modelo de 3 níveis:** `products` → `variations` (cada linha = variação numa loja, com link e último preço) → `price_history`. As antigas `variations` + `listings` viraram uma tabela só. A mesma variação em lojas diferentes é agrupada pelo GTIN (ou pelo nome da variação dentro do produto) e isso dá o **valor de mercado**.
- **Sem tabela `stores`:** a loja é o host da URL (`variations.store`). Atraso/modo de coleta por loja seguem fixos no código. `ponytail:` criar `stores` quando uma loja precisar de config própria (afiliado, delay).
- **Detecção de promoção falsa** (pedido do dono): mediana de 90 dias como preço normal, mínima da janela, valor em outras lojas; "queda" que só desfaz um aumento recente não vira deal (`assess_price`).
- `sync_state`, `provider_credentials`, `mcp_oauth_*` e `audit_log` ficam para as Fases 3/4; a `kv` continua local e fora do sync.

## 1. Contexto

Uma auditoria do código em `main` (`f1d7cad`) encontrou quatro classes de problema:

1. **Integridade de dados.**
   - Dinheiro está guardado em `float` e datas em texto.
   - Não há unicidade em nome de classe nem em GTIN, e o MCP cria duplicatas a cada nova tentativa.
   - O resultado do Motor 2 fica num JSON em texto (`deals.details`).
   - A `kv` mistura segredo (`ml_token`) com estado do sync.
2. **Perda de dados.**
   - O deal é gravado com `alerted=1` antes do envio, então um alerta que falha some (`app/scraping/compare.py:52-72`).
   - O refresh token do ML só é commitado junto com o próximo deal (`app/marketplaces/mercadolivre.py:46-51`).
   - Uma exceção num item descarta o ciclo inteiro (`app/scraping/hunt.py:16-40`).
3. **Segurança.**
   - **XSS refletido** em `/login`: o `state` é interpolado no HTML sem escape (`app/mcp/oauth_provider.py:139`). Essa origem também serve o portal, que guarda o token no `localStorage`.
   - Senha OAuth e bearer do MCP caem no `PORTAL_TOKEN` quando não configurados (`oauth_provider.py:52-65`).
   - Tokens OAuth ficam só em memória, e `state_mapping` e o DCR crescem sem limite.
   - O backup vai para o R2 com o `ml_token` em texto claro (`app/backup/snapshot.py:50`).
4. **Usabilidade do MCP.**
   - Nenhuma tool declara `outputSchema` (os TypedDicts de `app/mcp/schemas.py` não são usados).
   - Os erros chegam ao modelo como "Error executing tool X", sem a causa.
   - Não há paginação, não há como editar ou desativar um listing, e não há busca.

## 2. Objetivos e não objetivos

**Objetivos**
- O schema impõe as regras de negócio: unicidade, tipos e estados explícitos.
- Nenhum caminho perde dado ou alerta em silêncio.
- Segredos nunca ficam em texto claro fora do `.env`; tokens só como hash.
- O MCP tem contrato tipado (`outputSchema` + `structuredContent`), erros acionáveis, tools idempotentes e paginação.
- Toda escrita feita pelo MCP fica registrada (quem, o quê, quando).

**Não objetivos**
- Code Mode (critérios de reavaliação na §6.4).
- Trocar SQLite como fonte da verdade.
- Multiusuário (existe um único dono; `actor` identifica o *cliente*, não a pessoa).

## 3. Schema atual (as-is)

```mermaid
erDiagram
    product_classes ||--o{ variations : ""
    variations ||--o{ listings : ""
    listings ||--o{ price_history : ""
    listings ||--o{ deals : ""
    product_classes { int id PK
      text name "sem unique" }
    variations { int id PK
      int class_id FK
      text name "unique(class_id,name)"
      text gtin "sem unique" }
    listings { int id PK
      int variation_id FK
      text site "texto livre"
      text url UK
      float target_price
      float last_price
      int enabled }
    price_history { int id PK
      int listing_id FK
      float price
      text seen_at }
    deals { int id PK
      int listing_id FK
      float buy_price
      text best_channel
      float profit
      text details "JSON em texto"
      int alerted }
    kv { text key PK
      text value "ml_token + sync_wm_*" }
```

Outros lugares com estado:
- **Fora do banco:** o OAuth do MCP (em memória) e o `config/sites.yaml` (legado).
- **D1:** `cycle_locks`, `deals_recent` e `kv`. Continuam como estão.

## 4. Schema alvo (to-be)

```mermaid
erDiagram
    stores ||--o{ listings : ""
    product_classes ||--o{ variations : ""
    variations ||--o{ listings : ""
    listings ||--o{ price_history : ""
    listings ||--o{ deals : ""
    deals ||--o{ market_quotes : ""
    mcp_oauth_clients ||--o{ mcp_oauth_tokens : ""
```

### 4.1 Convenções (valem para todas as tabelas)

| Regra | Implementação |
|---|---|
| Dinheiro | `INTEGER` em centavos, sufixo `_cents`. A API e o MCP expõem `*_brl` com 2 casas (conversão num helper único) |
| Percentual | `INTEGER` em basis points, sufixo `_bp` (1550 = 15,50%) |
| Datas | Sempre UTC. Um `TypeDecorator` `UTCDateTime` grava texto ISO-8601 com `Z` no SQLite e `timestamptz` no PG. Mesmo formato do D1 |
| Booleanos | `Boolean` |
| Estados | `String` + `CHECK (col IN (...))`. Sem tipo enum nativo, para funcionar igual em SQLite e PG |
| Exclusão | Nunca usar hard delete. Usar `archived_at`. FKs com `ON DELETE RESTRICT` |
| Autoria | `created_by` / `updated_by` nas tabelas de catálogo (`cli`, `cycle`, `mcp:<client_id>`, `api`) |
| PK | `INTEGER` autoincrement com `sqlite_autoincrement=True`, para que um id nunca seja reusado (o watermark do sync depende disso) |

### 4.2 Tabelas

**`stores`** (nova; substitui `listings.site` e o `sites.yaml`)
| coluna | tipo | regra |
|---|---|---|
| id | int PK | |
| slug | text | UNIQUE, `[a-z0-9-]+` |
| name | text | |
| domain | text | UNIQUE. A URL do listing precisa ter este host ou um subdomínio dele |
| scrape_mode | text | CHECK `jsonld`/`list` |
| min_delay_s, max_delay_s | int | CHECK `0 < min <= max` |
| affiliate_template | text null | ex.: `{url}?tag=ID` (Fase 1 do roadmap) |
| enabled | bool | |
| created_at, updated_at | UTCDateTime | |

**`product_classes`**
- `name_norm`: UNIQUE, igual a `lower(trim(name))` sem acentos. Faz `register_product_class` virar get-or-create.
- Colunas novas: `archived_at`, `created_by`, `updated_by`.

**`variations`**
- `gtin`: validar o dígito verificador (GTIN-8/12/13/14) e normalizar sem zeros à esquerda. Índice UNIQUE **parcial** `WHERE gtin IS NOT NULL` (SQLite e PG suportam).
- O scraper só preenche o `gtin` se ele estiver vazio **e** for válido.
- Colunas novas: `archived_at`, `created_by`, `updated_by`.

**`listings`**
| coluna | tipo | regra |
|---|---|---|
| store_id | FK stores | substitui `site` |
| url | text UK | validada por `assert_public_http_url` e pelo domínio da loja |
| external_id | text null | ex.: `MLB123` ou id do produto no catálogo do ML |
| title, image_url | text | |
| target_price_cents | int null | CHECK > 0 |
| last_price_cents | int null | cache do último preço |
| last_seen_at | UTCDateTime null | |
| last_status | text | CHECK `ok`/`out_of_stock`/`not_found`/`blocked`/`parse_error`/`never` |
| consecutive_failures | int | default 0. No limite `MAX_FAILURES`, o listing é desativado e gera alerta de saúde |
| enabled | bool | |
| archived_at, created_by, updated_by, created_at, updated_at | | |

Índices: `(enabled, archived_at)` e `(updated_at)`.

**`price_history`**
- Colunas: `price_cents` int e `in_stock` bool.
- `seen_at` vira UTCDateTime.
- Índice `(listing_id, seen_at DESC)`.
- Retenção: sem downsampling por enquanto (`ponytail:` revisar quando passar de 1M de linhas).

**`deals`**
| coluna | tipo | regra |
|---|---|---|
| listing_id, variation_id | FK | |
| buy_price_cents | int | |
| reason_code | text | CHECK `target_price`/`below_average` |
| reference_price_cents | int null | média histórica usada na decisão |
| alert_status | text | CHECK `skipped`/`pending`/`sent`/`failed`/`deduped` |
| alerted_at | UTCDateTime null | |
| created_at | UTCDateTime | |

- Índices: `(listing_id, created_at)` e `(alert_status, created_at)`.
- **Saem** `best_channel`, `market_price`, `profit`, `margin` e `details`: passam a vir de `market_quotes`.

**`market_quotes`** (nova; substitui `deals.details`)
| coluna | tipo |
|---|---|
| deal_id | FK deals |
| channel | text CHECK `mercadolivre`/`shopee` |
| median_price_cents, net_cents, profit_cents | int |
| margin_bp | int |
| samples | int |
| best_url | text null (link de afiliado, Fase 1) |

O "melhor canal" é `ORDER BY profit_cents DESC LIMIT 1`. O índice é `(deal_id)`.

**`sync_state`** (substitui `kv.sync_wm_*`)
- Colunas: `table_name` PK, `watermark_id` int, `watermark_updated_at` UTCDateTime, `last_synced_at`.

**`provider_credentials`** (substitui `kv.ml_token`; **só se a D2 da §9 exigir**)
- Colunas: `provider` PK, `ciphertext` (Fernet; a chave fica em `CREDENTIALS_KEY` no env), `expires_at`, `updated_at`.
- `cryptography` já vem instalada como dependência transitiva: promover a dependência direta e fixar a versão.

**`mcp_oauth_clients`**
- Colunas: `client_id` PK, `client_info` JSON, `created_at`, `last_used_at`.
- Limite: no máximo `MCP_MAX_CLIENTS` (default 20). Clientes sem uso há 30 dias são removidos.

**`mcp_oauth_tokens`**
- Colunas: `token_hash` PK (SHA-256 hex), `kind` CHECK `access`/`refresh`, `client_id` FK, `scopes`, `expires_at`, `revoked_at`, `created_at`.
- A consulta é sempre pelo hash. O token em claro nunca vai para o banco nem para o log.
- Códigos de autorização e `state` continuam **em memória**, com TTL de 10 min e no máximo 1000 entradas.
  `ponytail: exige uma única máquina no Fly; com várias máquinas, mover para a tabela.`

**`audit_log`**
- Colunas: `id`, `at`, `actor`, `action` (`create`/`update`/`archive`/`run_cycle`/...), `entity`, `entity_id`, `changes` JSON (antes/depois, **sem segredos**).
- É gravado na **mesma transação** da escrita.

**`kv`**: removida ao fim da migração.

### 4.3 O que vai para o Supabase

O sync passa a usar uma **allowlist explícita**:

```
stores, product_classes, variations, listings, price_history, deals, market_quotes
```

O resto nunca sai do runner: `sync_state`, `provider_credentials`, `mcp_oauth_*`, `audit_log`.

Regras do sync:
- O catálogo fica incremental por `updated_at`; `price_history`, `deals` e `market_quotes` por id.
- As escritas do MCP **não** chamam o sync dentro da tool. Elas disparam um sync em background com single-flight (no máximo um rodando).

## 5. Integridade e concorrência

| # | Requisito | Onde |
|---|---|---|
| I1 | SQLite com `PRAGMA journal_mode=WAL` e `busy_timeout=5000` | `app/database/session.py`, listener de `connect` |
| I2 | O lock do ciclo vale para o processo todo e fica **dentro** de `run_cycle` (webhook, CLI e MCP) | `app/scraping/cycle.py` |
| I3 | Savepoint por item no Motor 1 (`begin_nested`). Uma falha marca `last_status` e soma `consecutive_failures` sem derrubar o ciclo | `app/scraping/hunt.py` |
| I4 | Deal gravado com `alert_status='pending'`, depois envio, depois `sent`/`failed`/`deduped`. O `recent_deal` só considera `sent` | `compare.py`, `repository.py` |
| I5 | Credencial do ML persistida numa sessão própria, com commit imediato após o refresh | `marketplaces/mercadolivre.py` |
| I6 | Histórico sempre paginado: `ORDER BY seen_at DESC LIMIT n`, com `truncated`/`next_cursor`. Corrige o Worker, que hoje perde os preços **mais novos** quando o PostgREST corta em `max-rows` | API, MCP, `cloudflare/src/routes/products.ts` |

## 6. Contrato MCP v2

### 6.1 Regras gerais
1. **Saída estruturada sempre.** Toda tool anota o tipo de retorno com TypedDict de `app/mcp/schemas.py`. O SDK (`mcp==2.3.0`) gera o `outputSchema` e devolve o `structuredContent`, com o JSON duplicado no texto, como a spec pede.
2. **Erros acionáveis.** Toda falha esperada levanta `ToolError` com o JSON `{"code", "message", "hint", "details"}`. Códigos fechados: `not_found`, `duplicate`, `invalid_argument`, `forbidden`, `confirm_required`, `rate_limited`, `upstream_error`. Uma exceção inesperada continua genérica (não vaza stack).
3. **Idempotência.** As tools `register_*` mantêm o nome (o conector do Grok não quebra), viram get-or-create e devolvem `created: bool`.
4. **Paginação.** `limit` (default 50, máximo 200) e `cursor` opaco (base64 do último id ou timestamp). A resposta traz `{items, next_cursor}`.
5. **Unidades explícitas.** Os campos de dinheiro saem como `*_brl` (número com 2 casas) e as datas em ISO-8601 UTC. A descrição de cada tool diz isso.
6. **Annotations.** `readOnlyHint` nas tools de leitura; `destructiveHint`/`openWorldHint` em `run_hunt_once` e `test_telegram`. Toda tool tem `title`.
7. **Auditoria.** Toda escrita grava no `audit_log` com `actor = "mcp:" + client_id` do token.

### 6.2 Tools

| Tool | Tipo | Mudança |
|---|---|---|
| `register_product_class(name)` | escrita | get-or-create por `name_norm` |
| `register_variation(class_id, name, gtin?)` | escrita | get-or-create; GTIN validado; `duplicate` se o GTIN já pertence a outra variação |
| `register_listing(variation_id, url, title?, target_price_brl?)` | escrita | loja inferida pelo domínio (`invalid_argument` se não houver loja cadastrada); URL existente devolve o registro com `created=false` |
| `bulk_register_listings(items[≤50])` | escrita | **nova**; resultado por item, sem falhar o lote inteiro |
| `update_listing(id, target_price_brl?, enabled?)` | escrita | **nova** |
| `archive_listing(id)` | escrita | **nova** (soft delete) |
| `register_store(slug, name, domain, ...)` / `list_stores()` | escrita/leitura | **novas** |
| `search_catalog(q?, gtin?, url?, store?, enabled?, limit, cursor)` | leitura | **nova** |
| `get_listing(id)` | leitura | **nova**; inclui saúde (`last_status`, falhas) |
| `list_catalog(class_id?, limit, cursor)` | leitura | paginada |
| `list_deals(alert_status?, since?, include_quotes=false, limit, cursor, format)` | leitura | paginada; `quotes` opcionais |
| `get_listing_history(listing_id, days=30, limit, cursor, format)` | leitura | paginada, do mais novo para o mais antigo |
| `get_cycle_status()` | leitura | **nova**; último ciclo, duração, falhas por loja |
| `run_hunt_once(confirm)` / `test_telegram()` | ops | mantidas; usam o lock da I2 |

### 6.3 Formato da saída: JSON, TOON ou CSV
- **O contrato é sempre JSON estruturado** (`structuredContent`). Nada muda para quem consome o schema.
- As tools **tabulares** (`list_deals`, `get_listing_history`, `search_catalog`) aceitam `format: "json" | "toon" | "csv"`, que muda **só o texto** devolvido ao modelo.
- **TOON:** encoder próprio só para array de objetos planos e uniformes (cabeçalho `items[N]{a,b,c}:` mais linhas), com cerca de 20 linhas e sem dependência.
  `ponytail: só arrays planos; dado aninhado cai para JSON. Dependência oficial quando o toon-python sair do beta.`
- **Default `json`.** Estudos independentes mostram até ~18% menos tokens, mas com queda de acurácia em tool calling multi-turno (arXiv 2605.29676), então TOON fica opcional.
- **Pré-requisito técnico:** confirmar que o `MCPServer` 2.3 aceita devolver um `CallToolResult` com `structuredContent` em JSON e texto em TOON/CSV ao mesmo tempo. Se não aceitar, o `format` vira um campo `rendered` dentro do JSON.

### 6.4 Code Mode: fora do escopo
Com ~15 tools e pouco dado intermediário, o ganho é pequeno. O custo é um sandbox (Worker Loader / Dynamic Workers, beta e pago), a exposição de uma API RPC do runner e o risco de escape ou exfiltração.

Reavaliar quando **um** destes valer:
- mais de 40 tools;
- fluxos que encadeiam mais de 5 chamadas com dados grandes.

Se acontecer, os requisitos mínimos são:
- somente leitura, sobre a réplica Supabase com role read-only (nunca a `service_role`);
- `globalOutbound: null` (sem rede);
- limite de CPU e de tempo;
- código executado gravado no `audit_log`.

## 7. Requisitos de segurança

| # | Requisito | Prioridade |
|---|---|---|
| S1 | `/login`: aplicar `html.escape(state)`, recusar `state` desconhecido ou expirado, enviar `Content-Security-Policy: default-src 'self'; frame-ancestors 'none'` | **crítica, hotfix** |
| S2 | Segredos separados e obrigatórios: `PORTAL_TOKEN`, `MCP_OAUTH_PASSWORD`, `MCP_CLIENT_SECRET`. Remover o fallback para `PORTAL_TOKEN`. Faltou um, a funcionalidade responde 503 | crítica |
| S3 | Rate limit no `POST /login`: 5 tentativas a cada 15 min por IP (em memória). `ponytail: em memória, vale para uma máquina só` | alta |
| S4 | Tokens OAuth persistidos só como hash (§4.2); TTL em `state` e códigos; limite no DCR | alta |
| S5 | Backup cifrado antes do upload (Fernet com `BACKUP_KEY`) ou sem credenciais. O `ml_token` nunca em texto claro | alta |
| S6 | `assert_public_http_url` e o domínio da loja validados em `register_listing` / `bulk_register_listings` | alta |
| S7 | Worker com role read-only própria no Supabase e views só com as colunas usadas (sai a `service_role`) | média |
| S8 | `audit_log` sem segredos: os argumentos passam por uma allowlist de campos antes de gravar | média |
| S9 | Validação de entrada na fronteira MCP: tamanhos máximos (`name` ≤ 200, `url` ≤ 2048), `target_price_brl` > 0, GTIN com dígito verificador | média |

## 8. Plano de execução

Cada fase é um PR independente. Os testes (`pytest`, `npm test`, `tsc --noEmit`) passam em todas.

### Fase 0: hotfix de segurança e integridade (sem mudança de schema)
- Itens: S1, S2, S3, I1, I2, I3 (só o savepoint, sem as colunas novas), I4 (usando `alerted`: gravar 0, enviar, marcar 1), I5 e I6.
- **Aceite:**
  - teste com `state=<script>` devolve HTML escapado e 400;
  - teste com falha simulada do Telegram mostra que o deal não fica como alertado;
  - teste com exceção num item mostra que os demais são gravados;
  - o histórico vem paginado do mais novo para o mais antigo, inclusive no Worker.

### Fase 1: contrato MCP (sem mudança de schema)
- Itens: §6.1 (1, 2, 4, 5, 6), as tools novas que não dependem de schema (`update_listing`, `search_catalog`, `get_listing`, `bulk_register_listings`) e S9.
- **Aceite:**
  - teste do `list_tools`: toda tool tem `outputSchema`, `title` e annotations;
  - teste de cliente MCP em memória: um erro devolve `isError` com `code` legível;
  - `register_listing` repetido devolve `created=false`.

### Fase 2: schema v2
1. Migração `0003`, aditiva: tabelas novas e colunas novas, com `op.batch_alter_table` por causa do SQLite.
2. Backfill na mesma migração:
   - `site` → `stores`;
   - floats → centavos (`round(x*100)`);
   - `details` JSON → `market_quotes`;
   - `alerted` → `alert_status`;
   - `kv.sync_wm_*` → `sync_state`;
   - `kv.ml_token` → `provider_credentials` (cifrado) ou descartado (D2);
   - `name_norm` calculado. Se houver duplicatas, a migração **falha** e lista os conflitos, sem mesclar nada sozinha.
3. Código passa a usar só as colunas novas, incluindo `get_cycle_status`, `archive_listing` e as tools de loja.
4. Migração `0004`: remover as colunas antigas e a `kv`.
5. Supabase: recriar a réplica (drop + `upgrade head` + sync completo). Ela é réplica, então não há dado a preservar. Atualizar as queries do Worker.

- **Aceite:** migrar uma cópia real de `data/ofertas.db` sem perder linhas; contagem de origem igual à de destino em cada tabela.

### Fase 3: OAuth persistente e auditoria
- Itens: S4, §6.1 item 7 e S8.
- **Aceite:**
  - depois de reiniciar o processo, o refresh token continua válido;
  - nenhum token em claro no SQLite (teste com `grep` no arquivo);
  - toda tool de escrita gera uma linha no `audit_log`.

### Fase 4: endurecimento e formatos
- Itens: S5, S7 e §6.3 (`format=toon|csv`).
- **Aceite:**
  - o backup no R2 não abre sem a `BACKUP_KEY`;
  - o Worker sem `service_role` continua servindo `/api/*`;
  - o teste de `format=toon` compara a saída com uma fixture.

## 9. Decisões pendentes (dono do projeto)

| # | Decisão | Default proposto |
|---|---|---|
| D1 | Renomear `product_classes`/`variations` para `products`/`variants`? | **Não.** Só renomear se o modelo mental atual não for este (classe → variação → anúncio por loja) |
| D2 | O ML funciona com `client_credentials` no catálogo (`/products/search` → `/products/{id}/items`)? | Se funcionar, **não guardar token do ML** (some `provider_credentials` e o comando `ml-auth`). Se não, tabela cifrada |
| D3 | Dinheiro no MCP/API em reais (`*_brl`) ou em centavos? | Reais com 2 casas (melhor para o LLM); centavos só no banco |
| D4 | Recriar a réplica Supabase na Fase 2? | Sim |
| D5 | Limite de falhas seguidas antes de desativar um listing (`MAX_FAILURES`) | 5 |

## 10. Referências
- Auditoria interna (2026-12-10): achados com arquivo e linha citados nas §1, §5 e §7.
- MCP spec 2025-11-25, tools e structured output: https://modelcontextprotocol.io/specification/2025-11-25/server/tools
- TOON: https://github.com/toon-format/toon · avaliação independente: https://arxiv.org/html/2605.29676
- Code Mode: https://blog.cloudflare.com/code-mode-mcp/ · https://www.anthropic.com/engineering/code-execution-with-mcp
