# Segurança

## Modelo de ameaça

Entradas não confiáveis: páginas HTML raspadas (XSS/SSRF via URLs), tools MCP sem auth de app, webhooks HMAC do Cron/DO, e a API REST do Supabase se RLS falhar. O runner guarda tokens (Telegram, ML, R2) e não deve logá-los. O portal é um SPA estático que só fala com a API via `X-Token`.

## Controles

- Auth: `PORTAL_TOKEN` / `RUNNER_WEBHOOK_SECRET` ausentes → 503 (nunca aberto); token só no header `X-Token`.
- RLS sem policies nas tabelas `public` (service_role ok; anon/authenticated sem acesso).
- SSRF: `assert_public_http_url` no route Playwright e em `register_variation`; portal só emite `http(s)` hrefs.
- Logs: erros httpx sem URL/token; Worker responde `upstream_error` genérico.
- Runtime uid 1000 (entrypoint root só para `chown` do volume `/app/data`), `shm_size` no `api`, worker só com env de backup/R2.
- MCP HTTP atrás de Cloudflare Access; aviso se bind off-loopback.
- Deps pinadas; `cloudflared` com tag fixa.

## Riscos aceitos

- **HMAC sem nonce** — janela de 5 min; dedupe + lock limitam replay útil.
- **OAuth ML sem `state`** — fluxo manual no CLI.
- **Backups com token ML sem criptografia** — bucket R2 privado.
- **Worker com `service_role` só para leitura** — evoluir para papel read-only.
- **Lock do ciclo por processo** — MCP e CLI podem sobrepor.
- **Prompt injection por títulos raspados** — mitigado pelo guard de URL e aprovação manual das tools de escrita no cliente MCP.
