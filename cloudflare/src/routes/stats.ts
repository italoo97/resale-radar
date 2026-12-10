import type { Env } from "../env";
import { json } from "../http";
import { supabaseGet } from "../supabase/client";

export async function handleStats(env: Env): Promise<Response> {
  const [products, variations, failing, prices, deals, last] = await Promise.all([
    countExact(env, "products", { archived_at: "is.null" }),
    countExact(env, "variations", { archived_at: "is.null" }),
    countExact(env, "variations", { last_status: "eq.error" }),
    countExact(env, "price_history", {}, "planned"), // tabela grande: estimativa do planner basta
    countExact(env, "deals", { alert_status: "eq.sent" }),
    supabaseGet<{ seen_at: string }[]>(env, "price_history", {
      select: "seen_at",
      order: "seen_at.desc",
      limit: "1",
    }),
  ]);
  return json({
    products,
    variations,
    variations_failing: failing,
    prices,
    deals,
    last_seen: last[0]?.seen_at ?? null,
  });
}

async function countExact(
  env: Env,
  table: string,
  extra: Record<string, string> = {},
  mode: "exact" | "planned" = "exact",
): Promise<number> {
  const base = (env.SUPABASE_URL || "").replace(/\/+$/, "");
  const key = env.SUPABASE_SERVICE_ROLE_KEY || "";
  const url = new URL(`${base}/rest/v1/${table}`);
  url.searchParams.set("select", "id");
  for (const [k, v] of Object.entries(extra)) url.searchParams.set(k, v);

  const res = await fetch(url.toString(), {
    method: "GET",
    headers: {
      apikey: key,
      Authorization: `Bearer ${key}`,
      Prefer: `count=${mode}`,
      Range: "0-0",
    },
  });
  const range = res.headers.get("content-range");
  if (range) {
    const total = range.split("/")[1];
    const n = Number.parseInt(total || "", 10);
    if (Number.isFinite(n)) return n;
  }
  if (!res.ok) return 0;
  const rows = (await res.json()) as unknown[];
  return Array.isArray(rows) ? rows.length : 0;
}
