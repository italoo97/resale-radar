/** Dedupe REALERT_HOURS via D1 (ops) e Supabase (canônico). */
import type { Env } from "../env";
import { supabaseConfigured, supabaseGet } from "../supabase/client";

export type DedupeResult = {
  fresh: boolean;
  source: "none" | "d1" | "supabase";
  prev_price?: number;
};

function hoursAgoIso(hours: number): string {
  return new Date(Date.now() - hours * 3600_000).toISOString();
}

function realertHours(env: Env): number {
  const n = Number.parseInt(env.REALERT_HOURS || "24", 10);
  return Number.isFinite(n) && n > 0 ? n : 24;
}

/** Mesma regra do runner: alerta se não houver recente ou se o preço caiu. */
function isFresh(prevPrice: number | null | undefined, buyPrice: number): boolean {
  if (prevPrice == null) return true;
  return buyPrice < prevPrice;
}

export async function checkD1(
  env: Env,
  listingId: number,
  buyPrice: number,
): Promise<DedupeResult> {
  const since = hoursAgoIso(realertHours(env));
  const row = await env.DB.prepare(
    `SELECT buy_price, created_at FROM deals_recent
     WHERE listing_id = ? AND alerted = 1 AND created_at >= ?
     ORDER BY created_at DESC LIMIT 1`,
  )
    .bind(listingId, since)
    .first<{ buy_price: number; created_at: string }>();

  if (!row) return { fresh: true, source: "none" };
  const fresh = isFresh(row.buy_price, buyPrice);
  return { fresh, source: "d1", prev_price: row.buy_price };
}

export async function checkSupabase(
  env: Env,
  listingId: number,
  buyPrice: number,
): Promise<DedupeResult> {
  if (!supabaseConfigured(env)) return { fresh: true, source: "none" };
  const since = hoursAgoIso(realertHours(env));
  const rows = await supabaseGet<{ buy_price: number; created_at: string }[]>(env, "deals", {
    select: "buy_price,created_at",
    listing_id: `eq.${listingId}`,
    alerted: "eq.1",
    created_at: `gte.${since}`,
    order: "created_at.desc",
    limit: "1",
  });
  const row = rows[0];
  if (!row) return { fresh: true, source: "none" };
  return {
    fresh: isFresh(row.buy_price, buyPrice),
    source: "supabase",
    prev_price: row.buy_price,
  };
}

/** D1 primeiro; se fresh, confirma no Supabase quando configurado. */
export async function shouldSendAlert(
  env: Env,
  listingId: number,
  buyPrice: number,
): Promise<DedupeResult> {
  const d1 = await checkD1(env, listingId, buyPrice);
  if (!d1.fresh) return d1;
  try {
    const sb = await checkSupabase(env, listingId, buyPrice);
    if (!sb.fresh) return sb;
  } catch {
    // Supabase indisponível: confia no D1
  }
  return { fresh: true, source: "none" };
}

export async function recordAlert(
  env: Env,
  listingId: number,
  buyPrice: number,
): Promise<void> {
  await env.DB.prepare(
    `INSERT INTO deals_recent (listing_id, buy_price, alerted, created_at)
     VALUES (?, ?, 1, ?)`,
  )
    .bind(listingId, buyPrice, new Date().toISOString())
    .run();
}
