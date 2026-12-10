/** Bindings e secrets do Worker. */
export interface Env {
  DB: D1Database;
  BACKUP: R2Bucket;
  SCHEDULER: DurableObjectNamespace;
  SERVICE: string;
  STAGE: string;
  /** TTL do mutex de ciclo (segundos). Default 3300 (~55 min). */
  LOCK_TTL_SECONDS?: string;
  /** Token do portal (secret). Vazio = auth desligada (só local/dev). */
  PORTAL_TOKEN?: string;
  /** https://<ref>.supabase.co */
  SUPABASE_URL?: string;
  /** Service role ou anon com SELECT liberado (secret). */
  SUPABASE_SERVICE_ROLE_KEY?: string;
  /** URL do runner que recebe POST hunt-once assinado. */
  RUNNER_WEBHOOK_URL?: string;
  /** Segredo HMAC compartilhado com o runner. */
  RUNNER_WEBHOOK_SECRET?: string;
  /** Horas de dedupe de alerta (default 24). */
  REALERT_HOURS?: string;
  /** Bot Telegram (secret) — envio no Worker. */
  TELEGRAM_TOKEN?: string;
  TELEGRAM_CHAT_ID?: string;
  /** Retenção R2 (stamps a manter). */
  BACKUP_RETAIN_COUNT?: string;
  BACKUP_PREFIX?: string;
}
