/** Bindings e secrets do Worker. */
export interface Env {
  DB: D1Database;
  BACKUP: R2Bucket;
  SCHEDULER: DurableObjectNamespace;
  SERVICE: string;
  STAGE: string;
  /** Token do portal (secret). Vazio = auth desligada (só local/dev). */
  PORTAL_TOKEN?: string;
  /** https://<ref>.supabase.co */
  SUPABASE_URL?: string;
  /** Service role ou anon com SELECT liberado (secret). */
  SUPABASE_SERVICE_ROLE_KEY?: string;
}
