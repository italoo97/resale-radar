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
| `register_product_class` | cria classe |
| `register_variation` | variação (+ gtin?) |
| `register_listing` | URL/loja a monitorar |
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

O processo `uvicorn` monta o MCP **streamable-http** em **`/mcp`**, com auth pelo mesmo `PORTAL_TOKEN` do portal:

| | |
|---|---|
| **URL pública** | `https://ofertas-runner.fly.dev/mcp/` (barra final; streamable-http) |
| **Auth** | `Authorization: Bearer <PORTAL_TOKEN>` **ou** header `X-Token: <PORTAL_TOKEN>` |
| **Toggle** | `MCP_HTTP=0` desliga o mount (default `1`) |

Não imprima o token. No Fly ele já está em `fly secrets` (`PORTAL_TOKEN`).

#### Grok Bot / connectors (UI)

1. Abra [grok.com/connectors](https://grok.com/connectors) → **New Connector** → **Custom**.
2. Transport: **Streamable HTTP**.
3. Server URL: `https://ofertas-runner.fly.dev/mcp/`
4. Auth / headers (static bearer ou custom header):
   - `Authorization: Bearer <PORTAL_TOKEN>`
   - (alternativa) `X-Token: <PORTAL_TOKEN>`

Grok Bot aceita static bearer e custom headers ([docs](https://docs.grok.com/grok-bot/mcp)).

#### Grok CLI / config.toml

```toml
[mcp_servers.ofertas]
url = "https://ofertas-runner.fly.dev/mcp/"
headers = { Authorization = "Bearer ${PORTAL_TOKEN}" }
```

Ou:

```bash
grok mcp add --transport http ofertas https://ofertas-runner.fly.dev/mcp/ \
  --header "Authorization: Bearer ${PORTAL_TOKEN}"
```

#### xAI API (`tools` remote MCP)

```json
{
  "type": "mcp",
  "server_url": "https://ofertas-runner.fly.dev/mcp/",
  "server_label": "ofertas",
  "authorization": "<PORTAL_TOKEN>"
}
```

(`authorization` vira `Authorization: Bearer …` no cliente xAI.)

### Dev local (processo MCP separado)

```bash
# bind só em loopback; use tunnel/Access se for expor
MCP_ALLOW_HUNT=0 python -m app.mcp --transport streamable-http --host 127.0.0.1 --port 8765 --path /mcp
```

Endpoint local: `http://127.0.0.1:8765/mcp`.

### Cloudflare Access (opcional, camada extra)

Se quiser Access **além** do `PORTAL_TOKEN`:

1. Zero Trust → **Access → Applications → Self-hosted** no hostname do runner (ou subdomínio).
2. Policy Service Auth + service token.
3. No Grok, some os headers `CF-Access-Client-Id` / `CF-Access-Client-Secret` **e** o Bearer/`X-Token`.

O Worker Cloudflare **não** embute o protocolo MCP — o bridge HTTP é o Python no runner. Ver [CLOUDFLARE.md](CLOUDFLARE.md).

Variáveis:

| Env | Efeito |
|---|---|
| `MCP_HTTP` | `1` (default) monta `/mcp` no uvicorn; `0` desliga |
| `MCP_TRANSPORT` | CLI: `stdio` / `streamable-http` / `sse` |
| `MCP_HOST` / `MCP_PORT` / `MCP_PATH` | CLI bind HTTP |
| `MCP_ALLOW_HUNT` | `1` para liberar `run_hunt_once` |
| `PORTAL_TOKEN` | auth do portal **e** do MCP HTTP público |

## Teste sem cliente

```bash
python -c "
from app.mcp.ops import list_deals
from app.mcp.service import list_catalog
print(list_catalog())
print(list_deals(limit=5))
"
```
