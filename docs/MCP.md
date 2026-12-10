# MCP — catálogo de ofertas

Servidor MCP **stdio** para Grok / Claude / Cursor cadastrarem o que monitorar:

`product_class` → `variation` → `listing`

Código: `app/mcp/catalog.py`

## Rodar

Na raiz do repo (com o venv ativo):

```bash
python -m app.mcp
```

O cliente MCP sobe esse comando como subprocesso (não precisa ficar rodando à mão).

## Tools

| Tool | Função |
|---|---|
| `register_product_class` | `name` → cria classe (ex. PlayStation 5) |
| `register_variation` | `class_id`, `name`, `gtin?` → variação (ex. 1TB) |
| `register_listing` | `variation_id`, `site`, `url`, `title`, `target_price?`, `enabled?` → URL/loja |
| `list_catalog` | `class_id?` → árvore classes → variações → listings |

Persistência: SQLAlchemy / SQLite (`DATABASE_URL` ou `DB_PATH`), mesmo banco do app.

## Cursor

Em **Cursor Settings → MCP** (ou `~/.cursor/mcp.json` / config do projeto), algo assim:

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

Ajuste o caminho do Python/`cwd` se o clone estiver em outro lugar. Reinicie o MCP / a janela do Cursor após salvar.

## Grok / outros clientes MCP

Qualquer cliente que fale MCP stdio: mesmo `command` + `args` + `cwd`.  
No Grok (quando houver painel de MCP / tools locais), aponte para o mesmo entrypoint `python -m app.mcp`.

Exemplo de fluxo para o agente:

1. `register_product_class(name="PlayStation 5")` → anote `id`
2. `register_variation(class_id=…, name="1TB")` → anote `id`
3. `register_listing(variation_id=…, site="amazon", url="https://…", title="PS5 1TB Amazon")`
4. `list_catalog()` para conferir

## Teste rápido sem cliente

```bash
python -c "
from app.mcp.catalog import register_product_class_impl, list_catalog_impl
print(register_product_class_impl('Demo Class'))
print(list_catalog_impl())
"
```
