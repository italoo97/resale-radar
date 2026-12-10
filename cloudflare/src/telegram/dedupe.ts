/** Dedupe REALERT_HOURS via D1 (rede de segurança; runner já dedupe antes). */
import type { Env } from "../env";

export type DedupeResult = {
  fresh: boolean;
  source: "none" | "d1";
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

/** Só D1: runner já fez dedupe; aqui é rede de segurança. */
export async function shouldSendAlert(
  env: Env,
  listingId: number,
  buyPrice: number,
): Promise<DedupeResult> {
  return checkD1(env, listingId, buyPrice);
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
