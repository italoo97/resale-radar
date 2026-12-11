# Portal de Ofertas — MVP

Monitora lojas, detecta preços abaixo do normal e compara com Mercado Livre e Shopee para dizer se vale a pena revender. Os alertas chegam no Telegram. Roda de graça na Oracle Always Free.

📐 [Arquitetura](docs/ARCHITECTURE.md) · 🗺️ [Roadmap](docs/ROADMAP.md) · 🔌 [MCP Grok+Claude](docs/MCP.md) · ☁️ [Cloudflare](docs/CLOUDFLARE.md) · 🚀 [Fly](docs/DEPLOY-FLY.md) · ⚙️ [GitHub Actions](docs/GITHUB-ACTIONS.md) · ✅ [E2E smoke](docs/E2E-SMOKE.md)

Dois motores:
- **Motor 1 (caçador)** visita as **variações ativas** do catálogo (MCP → DB), guarda o histórico de preço e diz se o preço atual é baixo de verdade: abaixo do normal (mediana de 90 dias), mínima histórica, abaixo do valor em outras lojas ou do `target_price`. "Promoção" que só desfaz um aumento recente é ignorada.
- **Motor 2 (comparador)** busca cada candidato no Mercado Livre e na Shopee, casa o produto pelo EAN ou pelo título (ancorado na **variation**), calcula o lucro líquido depois das taxas e manda alerta no Telegram se valer a pena.

```
app/
  cli.py              python -m app.cli …
  config/             settings (.env)
  core/               pricing, matching
  database/           session, repository, models
  scraping/           listings, browser, jsonld, hunt, compare, cycle
  marketplaces/       ML, Shopee
  notifications/      telegram
  api/                FastAPI + routes/  → uvicorn app.api:app
  mcp/                server, service, schemas, tools/  → python -m app.mcp
portal/  alembic/  docs/  tests/
```

O `.env` é lido automaticamente, tanto local quanto no Docker.

## 1. Rodar no seu PC (teste rápido)

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium
cp .env.example .env            # preencha o que já tiver
python -m pytest -q             # todos os testes devem passar
python -m app.cli hunt-once     # roda um ciclo
uvicorn app.api:app --port 8000 # portal em http://localhost:8000
```

O Motor 1 precisa de pelo menos 3 coletas (`MIN_HISTORY_POINTS`) para saber o que é o preço "normal". Antes disso, só o `target_price` dispara alerta.

## 2. Credenciais (todas grátis)

**Telegram (faça primeiro, leva 2 minutos)**
1. No Telegram, fale com o @BotFather, use `/newbot` e copie o token para `TELEGRAM_TOKEN`.
2. Mande qualquer mensagem pro seu bot. Depois fale com o @userinfobot e copie seu id para `TELEGRAM_CHAT_ID`.
3. Teste com `python -m app.cli test-telegram`.

**Mercado Livre**
1. Crie uma aplicação em developers.mercadolivre.com.br (a redirect URI pode ser `https://localhost/callback`; ela não é usada).
2. Coloque `ML_CLIENT_ID` e `ML_CLIENT_SECRET` no `.env` (no Fly: `fly secrets set`). Não precisa autorizar usuário: o sistema usa `client_credentials` e consulta o **catálogo** (`/products/search` → `/products/{id}/items`), porque a busca pública `/sites/MLB/search` está fechada para apps de terceiros.
3. Teste com `python -m app.cli test-market 7891000100103` (GTIN) ou `test-market "air fryer 4l"`.

**Shopee Afiliados**: peça acesso em affiliate.shopee.com.br. A aprovação é manual e pode levar alguns dias, então peça logo. Depois copie o App ID e o Secret da seção Open API. Se a busca vier vazia, confira os nomes dos campos do `productOfferV2` na doc do painel e ajuste a `QUERY` em `marketplaces/shopee.py`.

**TikTok Shop**: fica desativado no MVP.

Enquanto nenhum marketplace estiver configurado, o sistema já avisa as quedas de preço do Motor 1, uma vez por produto e de novo só se o preço cair mais.

## 3. Cadastrar o catálogo (MCP)

A fonte do Motor 1 é o catálogo no DB: **produto → variação (loja + link + último preço) → histórico**, não `sites.yaml`.
Use o MCP (`python -m app.mcp`) com `register_product` e `register_variation` (ver [docs/MCP.md](docs/MCP.md)).
O ciclo (`hunt-once` manual ou webhook do Cron+DO) lê só as variações ativas e grava o histórico de cada uma.
O `worker` local só faz backup periódico — o hunt horário vem do Cloudflare Cron + Durable Object.
Mantenha o intervalo do Cron gentil (60 min ou mais) e respeite os termos de uso das lojas.

## 4. Subir na Oracle Always Free

1. Crie uma VM **Ampere A1 (ARM)** com Ubuntu 22.04 ou 24.04. 1 OCPU e 6 GB já sobram pro MVP. Se aparecer "out of capacity", tente outro availability domain ou outro horário.
2. Na VM:
   ```bash
   sudo apt update && sudo apt install -y docker.io docker-compose-v2 git
   sudo usermod -aG docker $USER && newgrp docker
   git clone <seu-repo> ofertas && cd ofertas
   cp .env.example .env && nano .env
   # O container roda como uid 1000 (`app`): o volume local precisa ser gravável por ele.
   sudo chown -R 1000:1000 data
   docker compose up -d --build
   docker compose logs -f worker
   ```
3. A API só escuta em `127.0.0.1:8000`, então não precisa abrir porta no firewall da Oracle.

## 5. Acessar o portal de fora (Cloudflare Tunnel, grátis)

1. No painel da Cloudflare, vá em Zero Trust > Networks > Tunnels > Create tunnel (tipo cloudflared) e copie o token para `CF_TUNNEL_TOKEN`.
2. Em Public Hostname, aponte `ofertas.seudominio.com` para `http://api:8000`.
3. Rode `docker compose --profile tunnel up -d`.
4. Abra o portal, cole o `PORTAL_TOKEN` e salve.

Se quiser o front no **Cloudflare Pages**, publique só a pasta `portal/` e, no campo "URL da API" do portal, coloque o endereço do túnel.
Sem domínio próprio, `cloudflared tunnel --url http://localhost:8000` gera uma URL `trycloudflare.com` temporária para testes.

## 6. Migrar para VPS (Integrator ou outra)

Copie a pasta inteira, incluindo `data/` e `.env`, e rode `docker compose up -d --build`. Não precisa mudar nenhum código.
Se o volume crescer, troque o SQLite por Postgres. O SQL usado é padrão: basta trocar o `connect()` em `db.py` por psycopg e ajustar o `AUTOINCREMENT` para `SERIAL`.

## Ajustes principais (.env)

| Variável | O que faz |
|---|---|
| `DROP_PCT` | queda mínima em relação à média histórica (0.20 = 20%) |
| `ML_FEE_PCT`, `SHOPEE_FEE_PCT` | taxa estimada de cada canal, ajuste pra sua categoria |
| `*_FIXED_FEE` | custo fixo por venda |
| `SHIPPING_COST` | frete pra você receber o produto |
| `MIN_MARGIN_PCT`, `MIN_PROFIT` | quando um negócio vale alerta |
| `MATCH_THRESHOLD` | rigor do casamento por título (0 a 100) |
