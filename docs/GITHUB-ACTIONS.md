# GitHub Actions — CI/CD (resale-radar)

Repo: **https://github.com/italoo97/resale-radar**  
Remote SSH: `git@github.com:italoo97/resale-radar.git`  

Nota: o remoto GitHub está em **object-format=sha256** (vazio assim criado). O clone local foi convertido para sha256 para permitir push. Os workflows **não** usam `actions/checkout` (init sha1); fazem `git init --object-format=sha256` + fetch do `GITHUB_SHA`.
## Branch strategy

| Branch | Role |
|---|---|
| **`main`** | Produção. Push aqui dispara **Deploy** (Fly + Cloudflare Worker) depois dos testes. |
| `fix/security-hardening` | Tip do hardening de segurança (pode alinhar com `main`). |
| `cursor/*-d608` | Branches de agent/feature; CI roda, **não** faz deploy. |
| `fix/**` | Fixes; CI only. |

Fluxo: trabalhe em `cursor/…` ou `fix/…` → PR → merge em **`main`** → Actions faz deploy.

## Workflows

| File | When | What |
|---|---|---|
| `.github/workflows/ci.yml` | PR + push em `main` / `fix/**` / `cursor/**` | `pytest` + `cloudflare` `npm test` |
| `.github/workflows/deploy.yml` | Push em **`main`** (+ `workflow_dispatch`) | Mesmos testes → `wrangler deploy` + `flyctl deploy --remote-only` |

Apps alvo (já existentes na conta; IDs no repo, secrets fora do git):

- Fly: **`ofertas-runner`** (`fly.toml`, região `gru`)
- Worker: **`ofertas`** (`cloudflare/wrangler.toml` → `ofertas.italoo97.workers.dev`)

## Secrets do GitHub (obrigatórios para Deploy)

Crie em **Settings → Secrets and variables → Actions**. **Não** cole tokens no chat nem no código.

| Secret | Como obter | Uso |
|---|---|---|
| `FLY_API_TOKEN` | Com Fly CLI logado localmente: `fly tokens create deploy -x 999999h` (copie o token uma vez). Conta atual: `italohugodf39@gmail.com` via `fly auth whoami`. Preferir **Repository secret**. Se estiver só como **Environment secret**, o environment deve chamar-se `FLY_API_TOKEN` (o job `deploy-fly` usa `environment: FLY_API_TOKEN`) **e** o secret dentro dele também `FLY_API_TOKEN`. | `flyctl deploy` |
| `CLOUDFLARE_API_TOKEN` | Cloudflare Dashboard → My Profile → API Tokens → Create Token. Template **Edit Cloudflare Workers** (ou custom com Workers Scripts Edit + Account read). | `wrangler deploy` |
| `CLOUDFLARE_ACCOUNT_ID` | Dashboard → qualquer domínio/Workers → Account ID (barra lateral direita), **ou** `npx wrangler whoami` com login local. | conta do Wrangler |

Os secrets de **runtime** (Telegram, `PORTAL_TOKEN`, `RUNNER_WEBHOOK_*`, `SUPABASE_*`, R2, etc.) **não** vão no GitHub Actions: ficam no Fly (`fly secrets`) e no Worker (`wrangler secret put`). O deploy só atualiza o código; não redefine esses valores.

## O que este workflow **não** faz

- Não roda migração Alembic/Supabase de produção.
- Não faz `wrangler secret put` / `fly secrets set`.
- Não inventa nem rotaciona tokens — se o secret faltar, o job falha com mensagem clara.

## Primeiro push / smoke

```bash
# remote (uma vez)
git remote add origin git@github.com:italoo97/resale-radar.git   # se ainda não existir

# depois de adicionar os 3 secrets no GitHub:
git push -u origin main
# Actions → Deploy deve ficar verde; senão o log indica secret ausente.
```

Verificação pós-deploy:

```bash
curl -s https://ofertas-runner.fly.dev/health
curl -s https://ofertas.italoo97.workers.dev/health
```
