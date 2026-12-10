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

O MCP HTTP **não tem autenticação própria**. Só exponha atrás do **Cloudflare Access** (service token). Nunca use `--host 0.0.0.0` sem Access na frente.

```bash
# bind só em loopback; a borda pública fica no Access + tunnel
MCP_ALLOW_HUNT=0 python -m app.mcp --transport streamable-http --host 127.0.0.1 --port 8765 --path /mcp
```

### Cloudflare Access (passo a passo curto)

1. No Zero Trust: **Access → Applications → Add an application → Self-hosted**.
2. Hostname público (ex.: `mcp.seudominio.com`) apontando via Tunnel para `http://127.0.0.1:8765`.
3. Policy: Service Auth (service token) — crie o token e guarde Client ID / Client Secret.
4. No cliente MCP (Grok), chame `https://mcp.seudominio.com/mcp` com os headers `CF-Access-Client-Id` e `CF-Access-Client-Secret`.

Endpoint local: `http://127.0.0.1:8765/mcp`. Remoto: só a URL atrás do Access.

No conector MCP do **Grok**, use a URL streamable-http (não stdio).  
O Worker Cloudflare **não** embute o protocolo MCP completo nesta etapa — o bridge HTTP é o processo Python no runner. Ver [CLOUDFLARE.md](CLOUDFLARE.md).

Variáveis:

| Env | Efeito |
|---|---|
| `MCP_TRANSPORT` | `stdio` / `streamable-http` / `sse` |
| `MCP_HOST` / `MCP_PORT` / `MCP_PATH` | bind HTTP |
| `MCP_ALLOW_HUNT` | `1` para liberar `run_hunt_once` |

## Teste sem cliente

```bash
python -c "
from app.mcp.ops import list_deals
from app.mcp.service import list_catalog
print(list_catalog())
print(list_deals(limit=5))
"
```
