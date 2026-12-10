import type { Env } from "./env";
import { requireToken } from "./auth";
import { corsPreflight, json } from "./http";
import { handleHealth } from "./routes/health";
import { handleDeals } from "./routes/deals";
import { handleHistory, handleProducts } from "./routes/products";
import { handleStats } from "./routes/stats";
import { missingSupabaseResponse, supabaseConfigured, SupabaseError } from "./supabase/client";

const HISTORY_RE = /^\/api\/products\/(\d+)\/history$/;

export async function route(request: Request, env: Env): Promise<Response> {
  if (request.method === "OPTIONS") {
    return corsPreflight();
  }
  if (request.method !== "GET") {
    return json({ ok: false, error: "method_not_allowed" }, 405);
  }

  const path = new URL(request.url).pathname.replace(/\/+$/, "") || "/";

  if (path === "/" || path === "/health") {
    return handleHealth(env);
  }

  // Smoke bindings (scaffold) — sem auth
  if (path === "/smoke/d1") {
    const row = await env.DB.prepare(
      "SELECT name FROM sqlite_master WHERE type='table' AND name='kv'",
    ).first<{ name: string }>();
    return json({ ok: true, kv_table: row?.name === "kv" });
  }
  if (path === "/smoke/do") {
    const id = env.SCHEDULER.idFromName("smoke");
    return env.SCHEDULER.get(id).fetch("https://do/ping");
  }
  if (path === "/smoke/r2") {
    const key = "smoke/hello.txt";
    await env.BACKUP.put(key, "ofertas-scaffold");
    const obj = await env.BACKUP.get(key);
    const text = obj ? await obj.text() : null;
    return json({ ok: true, key, bytes: text?.length ?? 0 });
  }

  const denied = requireToken(request, env);
  if (denied) return denied;

  if (!supabaseConfigured(env) && path.startsWith("/api/")) {
    return missingSupabaseResponse();
  }

  try {
    if (path === "/api/deals") return await handleDeals(request, env);
    if (path === "/api/products") return await handleProducts(request, env);
    if (path === "/api/stats") return await handleStats(env);
    const hist = path.match(HISTORY_RE);
    if (hist) return await handleHistory(request, env, Number(hist[1]));
  } catch (e) {
    if (e instanceof SupabaseError) {
      return json({ ok: false, error: e.message }, e.status >= 400 ? e.status : 502);
    }
    throw e;
  }

  return json({ ok: false, error: "not_found" }, 404);
}
