import type { Env } from "../env";
import { json } from "../http";

export class SupabaseError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

export function supabaseConfigured(env: Env): boolean {
  return Boolean(env.SUPABASE_URL?.trim() && env.SUPABASE_SERVICE_ROLE_KEY?.trim());
}

export function missingSupabaseResponse(): Response {
  return json(
    {
      ok: false,
      error: "supabase_not_configured",
      hint: "Defina SUPABASE_URL e SUPABASE_SERVICE_ROLE_KEY (wrangler secret / .dev.vars)",
    },
    503,
  );
}

/** GET PostgREST `/rest/v1/{path}?{query}`. */
export async function supabaseGet<T = unknown>(
  env: Env,
  path: string,
  query: Record<string, string> = {},
): Promise<T> {
  const base = (env.SUPABASE_URL || "").replace(/\/+$/, "");
  const key = env.SUPABASE_SERVICE_ROLE_KEY || "";
  if (!base || !key) {
    throw new SupabaseError("supabase_not_configured", 503);
  }
  const url = new URL(`${base}/rest/v1/${path.replace(/^\//, "")}`);
  for (const [k, v] of Object.entries(query)) {
    url.searchParams.set(k, v);
  }
  const res = await fetch(url.toString(), {
    method: "GET",
    headers: {
      apikey: key,
      Authorization: `Bearer ${key}`,
      Accept: "application/json",
    },
  });
  if (!res.ok) {
    const body = await res.text();
    throw new SupabaseError(`supabase ${res.status}: ${body.slice(0, 200)}`, res.status);
  }
  return (await res.json()) as T;
}
