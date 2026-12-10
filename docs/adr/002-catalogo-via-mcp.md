# ADR 002 — Catálogo via MCP (classe → variação → listing), não sites.yaml

- **Status:** Aceito
- **Data:** 2026-12-10 (America/Sao_Paulo)
- **Relacionado:** [ADR 001](001-arquitetura-hibrida.md); plano SDD (cancela `sites-reais`)

## Contexto

O MVP usa `config/sites.yaml` como lista de URLs para o Motor 1. O usuário rejeitou YAML como fonte de produtos: o catálogo deve ser registrado por agentes (Grok/Claude) via **MCP**, com hierarquia rica o bastante para comparar a mesma variação em várias lojas.

## Decisão

1. **Fonte de verdade do que monitorar** = banco (SQLite local → Supabase canônico), **não** `sites.yaml`.
2. Modelo:

   | Entidade | Exemplo | Papel |
   |---|---|---|
   | **product_class** | PlayStation 5 | Família / produto genérico |
   | **variation** | 800GB, 1TB | SKU lógico dentro da classe |
   | **listing** | Amazon, Extra, ML, Carrefour… | URL + loja de uma variação |
   | **price_history** | pontos no tempo | Preço **por listing** (e, por agregação, por variação) |

3. **MCP** expõe tools de registro/consulta (ex.: `register_product_class`, `register_variation`, `register_listing`, `list_catalog`) para Grok/Claude cadastrarem o que vigiar.
4. O **scraper** só atualiza preços dos **listings registrados**; não varre uma lista YAML de sites.
5. `config/sites.yaml` fica legado/opcional (dev fixtures); não é o caminho de produto.

## Consequências

- Schema atual (`products` flat + URL única) precisa migrar antes de popular catálogo real.
- Motor 1 passa a iterar `listings` ativos; matching entre lojas usa `variation_id`.
- Todo `sites-reais` (preencher YAML) fica **cancelado**; próximos passos = schema + MCP register.
- Motor 2 / deals continuam no plano, agora ancorados em variação/listing.

## Não-decisões (agora)

- DDL final (nomes de colunas, soft-delete, GTIN na variação vs listing).
- Implementação do servidor MCP e da migration — todos seguintes do plano.

> **Atualização (2026-12-11):** o catálogo virou produto → variação (loja + link + último preço) → histórico, e as tools mudaram (`register_product`, `register_variation`, ...). Ver [SDD-001](../sdd/SDD-001-dados-e-mcp.md).
