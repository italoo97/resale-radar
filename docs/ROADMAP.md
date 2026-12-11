# Roadmap

Princípio: **custo zero até provar que funciona**. Cada fase só começa quando a anterior gerou sinal real.

## Fase 0 — Validar (agora, R$ 0)

- [x] Motor 1, Motor 2, Telegram, portal, Docker
- [ ] Bot do Telegram criado e `test-telegram` ok
- [ ] Pedir acesso à **Shopee Afiliados** (aprovação manual, de 5 a 15 dias: é o gargalo)
- [ ] App no **Mercado Livre Developers** (`ML_CLIENT_ID`/`ML_CLIENT_SECRET`) + `test-market` com um GTIN real
- [ ] 5 a 10 listings reais via MCP (`register_*`), rodando `hunt-once` no PC por alguns dias
- [ ] Subir na Oracle Always Free

**Critério para avançar:** em 2 semanas, pelo menos alguns alertas por semana que você olharia e diria "isso é bom mesmo".
Se vierem muitos falsos positivos, ajuste `MATCH_THRESHOLD`, a `BLOCKLIST` em `matching.py` e as taxas no `.env` antes de seguir.

### Riscos conhecidos

- **Busca do Mercado Livre:** o ML vem restringindo o `/sites/MLB/search` para apps de terceiros. Se `test-market` retornar 403, o código registra o erro e segue, mas o ML fica sem dados. Alternativas: o endpoint de produtos do catálogo (`/products/search`) ou scraping da página de busca pelo mesmo Playwright.
- **Taxas:** os valores padrão do `.env` são estimativas. A taxa real muda por categoria e tipo de anúncio.
- **Oracle:** pode faltar capacidade ARM e ela pode recuperar VMs ociosas. Faça backup periódico de `data/`.

## Fase 1 — Alertas com link de afiliado

Objetivo: cada alerta leva o **seu** link de afiliado, então o próprio sistema pode gerar receita.

- **Shopee:** a Affiliate API já devolve `offerLink` (link com sua comissão). Hoje ele já vem em `Listing.url`; falta levar o link do anúncio mais barato até a mensagem.
  - Mudança: `evaluate_channel` passa a guardar `best_url` (link do anúncio mais próximo da mediana ou o mais barato) e o `format_deal` inclui esse link.
- **Mercado Livre:** o programa de afiliados gera links pelo painel/link builder. Verificar se há API ou parâmetro de URL estável. Se não houver, incluir o link do anúncio puro no MVP.
- **Loja de origem (Motor 1):** se a loja tiver programa (Amazon, Magalu, AliExpress), adicionar `affiliate_template` por site no `sites.yaml`, por exemplo `"{url}?tag=SEU-ID"`.
- **Canal público:** além do seu chat, mandar os alertas para um canal do Telegram (outro `TELEGRAM_CHAT_ID`). Separar o filtro dos dois: você recebe tudo e o canal recebe só os melhores.

## Fase 2 — TikTok Shop

Não há API pública de busca. Opções, da mais barata para a mais cara:
1. Programa de afiliados do TikTok Shop (verificar se há API para afiliados no Brasil).
2. Scraping com Playwright, que é frágil e tem bloqueio agressivo.
3. Serviço pago (Apify etc.), só se a Fase 1 já der receita.

## Fase 3 — VPS

Gatilhos: a Oracle começa a dar problema, você passa de ~200 URLs ou quer rodar vários workers.
- `docker compose up -d --build` na VPS, com a pasta `data/` copiada.
- Se trocar para Postgres: só `db.connect()` muda (ver `docs/ARCHITECTURE.md`).
- Cloudflare Tunnel e Pages continuam grátis e podem ficar.

## Melhorias técnicas (quando doer)

| Melhoria | Gatilho |
|---|---|
| Rodar sites em paralelo | ciclo passando de ~30 min |
| Proxy residencial | site começar a bloquear (403/captcha recorrente) |
| Gráfico de histórico no portal | a API `/api/products/{id}/history` já existe; falta só o front |
| Separar `pytest` num `requirements-dev.txt` | imagem Docker ficar grande |
| Backup automático do SQLite para o Cloudflare R2 (10 GB grátis) | depois de subir na Oracle |
