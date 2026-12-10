import type { Env } from "../env";
import { json } from "../http";
import { supabaseGet } from "../supabase/client";

export async function handleStats(env: Env): Promise<Response> {
  const [listings, classes, variations, prices, deals, last] = await Promise.all([
    countExact(env, "listings"),
    countExact(env, "product_classes"),
    countExact(env, "variations"),
    countExact(env, "price_history"),
    countExact(env, "deals", { alerted: "eq.1" }),
    supabaseGet<{ seen_at: string }[]>(env, "price_history", {
      select: "seen_at",
      order: "seen_at.desc",
      limit: "1",
    }),
  ]);
  return json({
    products: listings,
    classes,
    variations,
    prices,
    deals,
    last_seen: last[0]?.seen_at ?? null,
  });
}

async function countExact(
  env: Env,
  table: string,
  extra: Record<string, string> = {},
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
      Prefer: "count=exact",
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
