# MCP — catálogo de ofertas

Servidor MCP **stdio** modular para Grok / Claude / Cursor cadastrarem o que monitorar:

`product_class` → `variation` → `listing`

## Layout

```
app/mcp/
  server.py       # MCPServer + main (stdio)
  schemas.py      # TypedDicts de resposta
  service.py      # lógica de catálogo (sem protocolo)
  tools/
    catalog.py    # wrappers @tool
  __main__.py     # python -m app.mcp
```

## Rodar

```bash
python -m app.mcp
```

## Tools

| Tool | Função |
|---|---|
| `register_product_class` | `name` → cria classe (ex. PlayStation 5) |
| `register_variation` | `class_id`, `name`, `gtin?` → variação (ex. 1TB) |
| `register_listing` | `variation_id`, `site`, `url`, `title`, `target_price?`, `enabled?` |
| `list_catalog` | `class_id?` → árvore classes → variações → listings |

## Cursor

```json
{
  "mcpServers": {
    "ofertas-catalog": {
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

## Teste rápido sem cliente

```bash
python -c "
from app.mcp.service import register_product_class, list_catalog
print(register_product_class('Demo Class'))
print(list_catalog())
"
```
