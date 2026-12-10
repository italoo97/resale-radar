# Deploy Fly.io — runner Playwright (API + worker)

Substitui Oracle Always Free: o **mesmo Dockerfile** do `docker compose` sobe no Fly com Chromium, webhook `POST /internal/run-cycle` e backup periódico.

App prevista: **`ofertas-runner`** · região **`gru`** · volume **`ofertas_data`** → `/app/data`.

## Pré-requisitos

1. Conta Fly.io + CLI:
   ```bash
   curl -L https://fly.io/install.sh | sh
   export PATH="$HOME/.fly/bin:$PATH"
   fly auth login          # abre o browser; ou: fly auth signup
   fly auth whoami         # deve mostrar seu usuário
   ```
2. Segredos já usados no runner (`.env` local) — **não** commitar:
   - `RUNNER_WEBHOOK_SECRET` (igual ao Worker CF)
   - `TELEGRAM_*` / `TELEGRAM_WORKER_URL`
   - `DATABASE_URL` (Supabase, sync pós-ciclo)
   - `PORTAL_TOKEN` (se expor API além do webhook)
   - R2 (`R2_*`) se quiser upload de backup

## Launch (primeira vez)

Na raiz do repo:

```bash
cd /Users/italosantos/Desktop/Python/ofertas
export PATH="$HOME/.fly/bin:$PATH"

# Cria app + volume a partir do fly.toml (confirma no prompt se pedir)
fly launch --no-deploy --copy-config --name ofertas-runner --region gru

# Volume persistente para SQLite (se o launch não criou)
fly volumes create ofertas_data --region gru --size 1 --yes

# Segredos (valores só via stdin / env local — nunca echo no chat)
fly secrets set \
  RUNNER_WEBHOOK_SECRET \
  TELEGRAM_TOKEN \
  TELEGRAM_CHAT_ID \
  TELEGRAM_WORKER_URL \
  DATABASE_URL \
  PORTAL_TOKEN
# opcional R2:
# fly secrets set R2_ACCOUNT_ID R2_ACCESS_KEY_ID R2_SECRET_ACCESS_KEY R2_BUCKET
```

`fly secrets set KEY` sem `=` lê o valor do ambiente da shell (exporte antes a partir do `.env`).

## Deploy

```bash
fly deploy
fly status
fly apps open            # ou: curl -s https://ofertas-runner.fly.dev/health
```

URL pública típica: **`https://ofertas-runner.fly.dev`**  
Webhook do hunt: **`https://ofertas-runner.fly.dev/internal/run-cycle`**

O process `app` roda `/fly-entrypoint.sh` → `/fly-start.sh`: o entrypoint (root) faz `chown -R app:app /app/data` e cai para uid 1000; depois sobe `uvicorn` (porta 8000) + `python -m app.cli worker` (backup) no **mesmo** machine, compartilhando o volume SQLite. Sem isso, `ofertas.db` criado como root deixa a API com `attempt to write a readonly database`.

## Ligar o Cloudflare Cron → runner

Com o app no ar:

```bash
cd cloudflare
printf '%s' 'https://ofertas-runner.fly.dev/internal/run-cycle' \
  | npx wrangler secret put RUNNER_WEBHOOK_URL
```

Confirme que `RUNNER_WEBHOOK_SECRET` no Worker é o **mesmo** setado no Fly. Smoke:

```bash
curl -s https://ofertas.italoo97.workers.dev/health
# tick manual (se a rota de scheduler estiver exposta com auth):
# curl -s -X POST https://ofertas.italoo97.workers.dev/api/scheduler/tick
fly logs
```

Resposta esperada do webhook: **202** `accepted` (ciclo em background) ou **409** se já houver ciclo rodando.

## VM / Chromium

- `shared-cpu-2x` · **2048 MB** (Playwright)
- Chromium: `chromium_sandbox=False` (não-root); `shm_size` no compose/`fly` via volume/RAM adequado (`app/scraping/browser.py`)
- `auto_stop_machines = "off"` — o Cron da CF precisa achar o runner acordado

## Local vs Fly

| | Local | Fly |
|---|---|---|
| Imagem | `Dockerfile` via `docker compose` | mesmo `Dockerfile` |
| API | `uvicorn` no serviço `api` | `/fly-start.sh` |
| Worker | `python -m app.cli worker` | mesmo, em background no script |
| Dados | `./data` | volume `ofertas_data` |
| Hunt | webhook / `hunt-once` | só webhook CF Cron+DO |

## Troubleshooting

| Sintoma | Ação |
|---|---|
| `fly auth` / token | `fly auth login` |
| Health 503 no webhook | `RUNNER_WEBHOOK_SECRET` ausente no Fly |
| 401 no webhook | secret Fly ≠ Worker |
| Chromium OOM | subir memória no `fly.toml` (`memory = "4096mb"`) + `fly deploy` |
| SQLite some no redeploy | conferir `[mounts]` + `fly volumes list` |

## CI/CD

Deploy automático no push em `main`: ver [GITHUB-ACTIONS.md](GITHUB-ACTIONS.md).
