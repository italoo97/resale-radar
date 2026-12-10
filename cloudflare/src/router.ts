import type { Env } from "./env";
import { requireToken } from "./auth";
import { corsPreflight, json } from "./http";
import { handleHealth } from "./routes/health";
import { handleDeals } from "./routes/deals";
import { handleHistory, handleProducts } from "./routes/products";
import { handleStats } from "./routes/stats";
import { handleSchedulerStatus, handleSchedulerTick } from "./routes/scheduler";
import { handleTelegramAlert } from "./routes/telegram";
import { handleBackupRetain } from "./routes/backup";
import { missingSupabaseResponse, supabaseConfigured, SupabaseError } from "./supabase/client";

const HISTORY_RE = /^\/api\/products\/(\d+)\/history$/;

export async function route(request: Request, env: Env): Promise<Response> {
  if (request.method === "OPTIONS") {
    return corsPreflight();
  }

  const path = new URL(request.url).pathname.replace(/\/+$/, "") || "/";

  if (request.method === "GET" && (path === "/" || path === "/health")) {
    return handleHealth(env);
  }

  // Runner → Worker (HMAC), sem X-Token do portal
  if (request.method === "POST" && path === "/internal/telegram/alert") {
    return handleTelegramAlert(request, env);
  }
  if (request.method === "POST" && path === "/internal/backup/retain") {
    return handleBackupRetain(request, env);
  }

  if (request.method !== "GET" && request.method !== "POST") {
    return json({ ok: false, error: "method_not_allowed" }, 405);
  }

  const denied = requireToken(request, env);
  if (denied) return denied;

  if (path === "/api/scheduler/status" && request.method === "GET") {
    return handleSchedulerStatus(env);
  }
  if (path === "/api/scheduler/tick" && request.method === "POST") {
    return handleSchedulerTick(env);
  }

  if (request.method !== "GET") {
    return json({ ok: false, error: "method_not_allowed" }, 405);
  }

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
      console.error("supabase upstream", e.message, e.status);
      return json({ ok: false, error: "upstream_error" }, 502);
    }
    throw e;
  }

  return json({ ok: false, error: "not_found" }, 404);
}
