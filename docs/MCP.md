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

Modelo: **produto → variação (uma loja + link + último preço) → histórico**.

| Tool | Tipo | Papel |
|---|---|---|
| `register_product` | escrita | produto principal; idempotente por nome (ignora maiúsculas/acentos) |
| `register_variation` | escrita | variação numa loja: nome, URL pública, GTIN e preço-alvo opcionais; idempotente pela URL |
| `update_variation` | escrita | preço-alvo, ligar/desligar, arquivar (sem apagar histórico) |
| `bulk_register_variations` | escrita | até 50 variações por chamada (produto criado pelo nome), resultado por item; novas entram na frente da fila |
| `get_queue_status` | leitura | fila de verificação: nunca verificadas, atrasadas, falhando, tempo para zerar |
| `search_catalog` | leitura | texto, GTIN, URL ou loja; paginado |
| `list_catalog` | leitura | produtos com variações; paginado |
| `list_deals` | leitura | oportunidades com preço normal/mínimo/mercado e revenda; `format=json\|toon\|csv` |
| `get_price_history` | leitura | histórico + `verdict` (mínima histórica, abaixo do normal/mercado, **promoção falsa**…); `format` |
| `run_hunt_once` | ops | **guarded**: `MCP_ALLOW_HUNT=1` **e** `confirm=true`; erro `busy` se já houver ciclo |
| `test_telegram` | ops | smoke do canal de alertas |

### Contrato

- Toda tool declara `outputSchema` e devolve `structuredContent` (JSON). Dinheiro em **reais**, datas ISO-8601 UTC.
- Erros esperados chegam ao modelo como `isError` com JSON `{"code", "message", "hint"}`.
  Códigos: `not_found`, `duplicate`, `invalid_argument`, `forbidden`, `confirm_required`, `busy`, `upstream_error`.
- Listas: `limit` (máx. 200) + `cursor`; a resposta traz `next_cursor` (null na última página).
- `format=toon|csv` muda **só o texto** (economiza tokens em listas grandes); o `structuredContent` continua JSON.
- Escritas registram o autor (`created_by`/`updated_by` = `mcp:<client_id>`) e geram uma linha no `audit_log` com o que mudou.
- Login do Grok sobrevive a deploy/restart: tokens ficam no SQLite do runner (só o hash).

### Criar uma tool nova

1. Arquivo `app/mcp/tools/<nome>.py` com `register(server)` (descoberta automática).
2. Anote o retorno com um TypedDict de `app/mcp/schemas.py` (vira `outputSchema`) e passe `title` + `annotations`.
3. Lógica em `service.py`/`ops.py`; falhas esperadas com `contract.fail(code, message, hint=...)`.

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
| **Auth (CLI / xAI API)** | `Authorization: Bearer <MCP_CLIENT_SECRET>` ou `X-Token` |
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
5. Digite a senha do runner **só no formulário do browser** (`MCP_OAUTH_PASSWORD`).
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
  "authorization": "<MCP_CLIENT_SECRET>"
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
# Senha do formulário /login (obrigatória para o Grok):
#   openssl rand -hex 24   # guarde no password manager
#   fly secrets set MCP_OAUTH_PASSWORD -a ofertas-runner   # lê do env da shell
# Bearer estático para CLI (opcional; vazio = desativado):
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
| `MCP_OAUTH_PASSWORD` | Senha do `/login` OAuth. **Obrigatória**; sem ela o login responde 503 |
| `MCP_CLIENT_SECRET` | Bearer estático CLI/API. Vazio = desativado |
| `MCP_TRANSPORT` | CLI: `stdio` / `streamable-http` / `sse` |
| `MCP_HOST` / `MCP_PORT` / `MCP_PATH` | CLI bind HTTP |
| `MCP_ALLOW_HUNT` | `1` para liberar `run_hunt_once` |
| `PORTAL_TOKEN` | auth do portal **apenas** (não vale para o MCP) |

## Teste sem cliente

```bash
python -c "
from app.mcp.ops import list_deals
from app.mcp.service import list_catalog
print(list_catalog())
print(list_deals(limit=5))
"
```
