import type { Env } from "../env";
import { json } from "../http";
import { supabaseConfigured } from "../supabase/client";

export function handleHealth(env: Env): Response {
  return json({
    ok: true,
    service: env.SERVICE,
    stage: env.STAGE,
    supabase: supabaseConfigured(env),
    bindings: {
      d1: Boolean(env.DB),
      r2: Boolean(env.BACKUP),
      do: Boolean(env.SCHEDULER),
    },
  });
}
