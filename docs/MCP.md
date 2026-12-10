# MCP — Grok **e** Claude / Cursor

Servidor MCP único (`app/mcp`) para os dois clientes:

| Cliente | Transporte | Como conectar |
|---|---|---|
| **Claude / Cursor** | **stdio** (recomendado) | `python -m app.mcp` no `mcpServers` |
| **Grok** (e Claude remoto) | **streamable-http** | `python -m app.mcp --transport streamable-http` + URL `/mcp` |
| Ambos | SSE | `--transport sse` se o cliente exigir |

Cada tool é um módulo `app/mcp/tools/<nome>.py` com `register(server)`; o decorator chama `service`/`ops` direto. Descoberta automática via `pkgutil` (sem lista manual).

## Layout

```
app/mcp/
  server.py          # create_server + CLI transport
  service.py         # catálogo
  ops.py             # deals / history / hunt / telegram
  tools/<nome>.py    # um módulo por tool (register)
  __main__.py
```

## Como criar uma tool nova

1. Crie `app/mcp/tools/<nome>.py` com `def register(server):` e `@server.tool(...)`.
2. No decorator, chame `service` ou `ops` (não acesse o banco na tool).
3. Reinicie o MCP — a descoberta automática registra o módulo novo.

## Tools

| Tool | Papel |
|---|---|
| `register_product_class` | cria classe + sync SQLite→Supabase |
| `register_variation` | variação (+ gtin?) + sync |
| `register_listing` | URL/loja a monitorar + sync |
| `list_catalog` | árvore class → variation → listing |
| `list_deals` | deals (alertados por padrão) |
| `get_listing_history` | histórico por `listing_id` |
| `run_hunt_once` | **guarded**: `MCP_ALLOW_HUNT=1` **e** `confirm=true` |
| `test_telegram` | smoke do canal de alertas |

## Stdio — Claude / Cursor

```bash
python -m app.mcp
# ou
python -m app.mcp --transport stdio
```

### Cursor (`mcp.json` / settings)

```json
{
  "mcpServers": {
    "ofertas": {
      "command": "/Users/italosantos/Desktop/Python/ofertas/.venv/bin/python",
      "args": ["-m", "app.mcp"],
      "cwd": "/Users/italosantos/Desktop/Python/ofertas",
      "env": {
        "DB_PATH": "/Users/italosantos/Desktop/Python/ofertas/data/ofertas.db"
      }
    }
  }
}
```

### Claude Desktop

Mesmo bloco em `claude_desktop_config.json` (`mcpServers.ofertas`).

## HTTP — Grok (e clientes remotos)

### Produção (recomendado): mesmo app Fly `ofertas-runner`

O processo `uvicorn` monta o MCP **streamable-http** em **`/mcp`**, com **OAuth 2.1 + PKCE** (caminho Grok.com) e Bearer estático opcional (CLI / xAI API):

| | |
|---|---|
| **MCP URL** | `https://ofertas-runner.fly.dev/mcp/` (barra final) |
| **Auth (Grok.com Custom Connector)** | OAuth 2.1 authorization code + PKCE — **não** static bearer / `?token=` |
| **Auth (CLI / xAI API)** | `Authorization: Bearer <MCP_CLIENT_SECRET\|PORTAL_TOKEN>` ou `X-Token` |
| **Toggle** | `MCP_HTTP=0` desliga o mount (default `1`) |

**Nunca** cole `PORTAL_TOKEN` / `MCP_OAUTH_PASSWORD` / `MCP_CLIENT_SECRET` no chat. Segredos só em `fly secrets` / password manager / formulário `/login` no browser.

### Grok.com Custom Connector — passos exatos (OAuth)

O formulário Custom do [grok.com/connectors](https://grok.com/connectors) é **só OAuth** (recusa bearer estático). Use estes valores (client público pré-registrado, PKCE, sem secret):

| Campo | Valor |
|---|---|
| **MCP server URL** | `https://ofertas-runner.fly.dev/mcp/` |
| **Client ID** | `ofertas-grok` (ou o valor de `MCP_OAUTH_CLIENT_ID` no Fly) |
| **Client Secret** | *(deixe em branco)* |
| **Authorization Endpoint** | `https://ofertas-runner.fly.dev/authorize` |
| **Token Endpoint** | `https://ofertas-runner.fly.dev/token` |
| **Scopes** | `mcp` |
| **Token Auth Method** | `none (PKCE only)` |
| **Redirect URI** (fixo do lado Grok) | `https://grok.com/connectors-oauth-exchange-code/` |

Passo a passo:

1. Abra [grok.com/connectors](https://grok.com/connectors) → **New Connector** → **Custom**.
2. Cole a **MCP server URL** acima.
3. Preencha Client ID / endpoints / scope / Token Auth Method conforme a tabela (secret vazio).
4. **Save and Continue** — o browser abre `https://ofertas-runner.fly.dev/login`.
5. Digite a senha do runner **só no formulário do browser** (`MCP_OAUTH_PASSWORD` se existir; senão o mesmo valor do portal em `PORTAL_TOKEN`).
6. Após Authorize, o Grok guarda o access/refresh token no connector — não há token na URL (`?token=` é proibido).

Descoberta automática (clientes que suportam RFC 8414/9728):

- AS metadata: `https://ofertas-runner.fly.dev/.well-known/oauth-authorization-server`
- Protected resource: `https://ofertas-runner.fly.dev/.well-known/oauth-protected-resource/mcp`
- DCR (opcional): `POST https://ofertas-runner.fly.dev/register`

### Grok CLI / config.toml (Bearer estático)

Clientes que **aceitam** header Authorization (CLI / API), não o Custom Connector web:

```toml
[mcp_servers.ofertas]
url = "https://ofertas-runner.fly.dev/mcp/"
headers = { Authorization = "Bearer ${MCP_CLIENT_SECRET}" }
```

Ou:

```bash
grok mcp add --transport http ofertas https://ofertas-runner.fly.dev/mcp/ \
  --header "Authorization: Bearer ${MCP_CLIENT_SECRET}"
```

### xAI API (`tools` remote MCP)

```json
{
  "type": "mcp",
  "server_url": "https://ofertas-runner.fly.dev/mcp/",
  "server_label": "ofertas",
  "authorization": "<MCP_CLIENT_SECRET or PORTAL_TOKEN>"
}
```

(`authorization` vira `Authorization: Bearer …` no cliente xAI. Não use isso no Custom Connector web.)

### Dev local (processo MCP separado)

```bash
# bind só em loopback; use tunnel/Access se for expor
MCP_ALLOW_HUNT=0 python -m app.mcp --transport streamable-http --host 127.0.0.1 --port 8765 --path /mcp
```

Endpoint local: `http://127.0.0.1:8765/mcp`. OAuth do runner embutido exige o processo `uvicorn` (`app.api`).

### Cloudflare Access (opcional, camada extra)

Se quiser Access **além** do OAuth/Bearer:

1. Zero Trust → **Access → Applications → Self-hosted** no hostname do runner.
2. Policy Service Auth + service token.
3. Em clientes que aceitam headers custom (não o Custom Connector OAuth-only), some `CF-Access-Client-Id` / `CF-Access-Client-Secret`.

O Worker Cloudflare **não** embute o protocolo MCP — o bridge HTTP é o Python no runner. Ver [CLOUDFLARE.md](CLOUDFLARE.md).

### Segredos Fly (sem colar no chat)

```bash
export PATH="$HOME/.fly/bin:$PATH"
# Senha do formulário /login (opcional; senão usa PORTAL_TOKEN):
#   openssl rand -hex 24   # guarde no password manager
#   fly secrets set MCP_OAUTH_PASSWORD -a ofertas-runner   # lê do env da shell
# Bearer estático opcional para CLI (senão usa PORTAL_TOKEN):
#   fly secrets set MCP_CLIENT_SECRET -a ofertas-runner
# URL canônica (default no Fly via FLY_APP_NAME):
#   fly secrets set MCP_PUBLIC_BASE_URL=https://ofertas-runner.fly.dev -a ofertas-runner
```

Variáveis:

| Env | Efeito |
|---|---|
| `MCP_HTTP` | `1` (default) monta `/mcp` no uvicorn; `0` desliga |
| `MCP_PUBLIC_BASE_URL` | Issuer/resource base (default `https://$FLY_APP_NAME.fly.dev`) |
| `MCP_OAUTH_CLIENT_ID` | Client ID público pré-registrado (default `ofertas-grok`) |
| `MCP_OAUTH_PASSWORD` | Senha do `/login` OAuth; fallback = `PORTAL_TOKEN` |
| `MCP_CLIENT_SECRET` | Bearer estático CLI/API; fallback = `PORTAL_TOKEN` |
| `MCP_TRANSPORT` | CLI: `stdio` / `streamable-http` / `sse` |
| `MCP_HOST` / `MCP_PORT` / `MCP_PATH` | CLI bind HTTP |
| `MCP_ALLOW_HUNT` | `1` para liberar `run_hunt_once` |
| `PORTAL_TOKEN` | auth do portal + fallback OAuth login / static Bearer |

## Teste sem cliente

```bash
python -c "
from app.mcp.ops import list_deals
from app.mcp.service import list_catalog
print(list_catalog())
print(list_deals(limit=5))
"
```
