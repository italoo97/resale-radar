# Supabase — schema e conexão

Réplica de leitura do SQLite: `products` → `variations` → `price_history` (+ `deals`, `market_quotes`), aplicada via Alembic (`alembic upgrade head`). A `kv` existe mas nunca é sincronizada.

## `DATABASE_URL`

1. No painel Supabase: **Project Settings → Database → Connection string → Session pooler**.
2. Porta **5432** (session). Não use Transaction pooler (**6543**) para migrations/DDL.
3. Scheme SQLAlchemy: `postgresql+psycopg://` (não `postgres://`).
4. SSL: acrescente `?sslmode=require` (obrigatório no pooler).
5. Coloque só no `.env` local — nunca no git.

`app.database.session.normalize_database_url` corrige scheme e injeta `sslmode=require` em hosts `*.supabase.com` se faltar.

## Dependência

```bash
pip install 'psycopg[binary]>=3.2'   # já em requirements.txt
```

## Migrar

```bash
# com DATABASE_URL no .env
alembic upgrade head
# ou
python -c "from app.database.session import upgrade_to_head; upgrade_to_head()"
```

## Quirks (pooler / SSL)

| Situação | O que fazer |
|---|---|
| `sslmode` ausente | conexão recusada → `?sslmode=require` |
| Transaction pooler `:6543` | prepared statements / DDL instáveis → Session `:5432` |
| `postgres://` no URI | SQLAlchemy 2 + psycopg3 → trocar para `postgresql+psycopg://` |
| IPv6 / rede restrita | Session pooler costuma funcionar melhor que direct `db.<ref>.supabase.co` |
| Senha com caracteres especiais | URL-encode (`@` → `%40`, etc.) |

## Papéis

| Variável | Papel |
|---|---|
| `DB_PATH` | Cache local do runner (sempre SQLite) |
| `DATABASE_URL` | Canônico remoto (Supabase). Vazio = sync off |

O ciclo e o MCP escrevem no SQLite. Após o ciclo (ou `python -m app.cli sync-supabase`), `app.sync.sync_to_supabase` faz upsert de `products`, `variations`, `price_history`, `deals` e `market_quotes` no Postgres, preservando IDs.

## Row Level Security (RLS)

Migração `20261210_0002` habilita RLS nas tabelas públicas (sem policies). Com isso, `anon` / `authenticated` não leem nem escrevem; a `service_role` do Worker continua (bypassa RLS).

Conferir que a anon key **não** devolve dados:

```bash
curl -sS "$SUPABASE_URL/rest/v1/variations?select=id" \
  -H "apikey: $SUPABASE_ANON_KEY" \
  -H "Authorization: Bearer $SUPABASE_ANON_KEY"
```

Tem que devolver `[]` ou erro de permissão — **nunca** linhas reais. (Não rode `alembic upgrade` contra produção a partir deste agente; aplique a migração no seu fluxo habitual.)

```bash
python -m app.cli sync-supabase
```

Pacote: `app/sync/` (`export.py`, `upsert.py`, `service.py`).
