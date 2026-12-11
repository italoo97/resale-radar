# Segurança

## Modelo de ameaça

Entradas não confiáveis: páginas HTML raspadas (XSS/SSRF via URLs), tools MCP sem auth de app, webhooks HMAC do Cron/DO, e a API REST do Supabase se RLS falhar. O runner guarda tokens (Telegram, ML, R2) e não deve logá-los. O portal é um SPA estático que só fala com a API via `X-Token`.

## Controles

- Auth: `PORTAL_TOKEN` / `RUNNER_WEBHOOK_SECRET` ausentes → 503 (nunca aberto); token só no header `X-Token`.
- RLS sem policies nas tabelas `public` (service_role ok; anon/authenticated sem acesso).
- SSRF: `assert_public_http_url` no route Playwright e em `register_variation`; portal só emite `http(s)` hrefs.
- Logs: erros httpx sem URL/token; Worker responde `upstream_error` genérico.
- Runtime uid 1000 (entrypoint root só para `chown` do volume `/app/data`), `shm_size` no `api`, worker só com env de backup/R2.
- MCP HTTP: OAuth 2.1 + PKCE com senha dedicada (`MCP_OAUTH_PASSWORD`, sem fallback para `PORTAL_TOKEN`); login com `state` escapado e validado, CSP sem script, 5 tentativas por IP a cada 15 min.
- Tokens OAuth do MCP persistidos **só como SHA-256** (`mcp_oauth_tokens`), com rotação de refresh e revogação da concessão inteira; clientes DCR limitados (`MCP_MAX_CLIENTS`) e removidos após 30 dias sem uso.
- `audit_log`: escritas do MCP (com diff campo a campo, sem segredos), ciclos disparados, registro/emissão/revogação de tokens e logins com senha errada. Não é sincronizado com o Supabase.
- Deps pinadas; `cloudflared` com tag fixa.

## Riscos aceitos

- **HMAC sem nonce** — janela de 5 min; dedupe + lock limitam replay útil.
- **Backups sem criptografia** — bucket R2 privado. Desde o catálogo do ML via `client_credentials`, não há mais token do ML guardado no banco (o token vive só em memória).
- **Worker com `service_role` só para leitura** — evoluir para papel read-only.
- **Lock do ciclo por processo** — vale para webhook, MCP e CLI no mesmo processo; com mais de uma máquina, usar o lock do DO.
- **Códigos de autorização e `state` em memória** — vida de minutos; exige uma máquina Fly só (um restart no meio do login pede para refazer o login).
- **Prompt injection por títulos raspados** — mitigado pelo guard de URL e aprovação manual das tools de escrita no cliente MCP.
