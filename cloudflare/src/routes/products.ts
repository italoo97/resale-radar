import type { Env } from "../env";
import { json } from "../http";
import { supabaseGet } from "../supabase/client";

type VariationRow = {
  id: number;
  product_id: number;
  name: string;
  gtin: string | null;
  store: string;
  url: string;
  title: string;
  image_url: string | null;
  target_price_cents: number | null;
  last_price_cents: number | null;
  last_seen_at: string | null;
  last_status: string;
  consecutive_failures: number;
  enabled: boolean;
  created_at: string;
  updated_at: string;
  products: { name: string } | null;
};

const brl = (cents: number | null | undefined) => (cents == null ? null : cents / 100);

/** Variações monitoradas (o portal chama de "produtos"). Dinheiro sai em reais. */
export async function handleProducts(request: Request, env: Env): Promise<Response> {
  const limit = clampInt(new URL(request.url).searchParams.get("limit"), 200, 1, 1000);
  const rows = await supabaseGet<VariationRow[]>(env, "variations", {
    select:
      "id,product_id,name,gtin,store,url,title,image_url,target_price_cents,last_price_cents," +
      "last_seen_at,last_status,consecutive_failures,enabled,created_at,updated_at,products(name)",
    archived_at: "is.null",
    order: "updated_at.desc",
    limit: String(limit),
  });
  return json(
    rows.map((v) => ({
      id: v.id,
      product_id: v.product_id,
      product_name: v.products?.name ?? null,
      name: v.name,
      gtin: v.gtin,
      store: v.store,
      url: v.url,
      title: v.title,
      image_url: v.image_url,
      target_price: brl(v.target_price_cents),
      last_price: brl(v.last_price_cents),
      last_seen_at: v.last_seen_at,
      last_status: v.last_status,
      consecutive_failures: v.consecutive_failures,
      enabled: v.enabled,
      archived: false,
      created_at: v.created_at,
      updated_at: v.updated_at,
    })),
  );
}

/** Histórico do mais novo para o mais antigo: um corte por `limit` nunca perde os recentes. */
export async function handleHistory(request: Request, env: Env, variationId: number): Promise<Response> {
  const params = new URL(request.url).searchParams;
  const days = clampInt(params.get("days"), 90, 1, 3650);
  const limit = clampInt(params.get("limit"), 500, 1, 1000);
  const since = new Date(Date.now() - days * 86_400_000).toISOString();
  const rows = await supabaseGet<{ price_cents: number; in_stock: boolean; seen_at: string }[]>(
    env,
    "price_history",
    {
      select: "price_cents,in_stock,seen_at",
      variation_id: `eq.${variationId}`,
      seen_at: `gte.${since}`,
      order: "seen_at.desc,id.desc",
      limit: String(limit + 1),
    },
  );
  const items = rows.slice(0, limit).map((r) => ({
    price: brl(r.price_cents),
    in_stock: r.in_stock,
    seen_at: r.seen_at,
  }));
  return json({ items, count: items.length, truncated: rows.length > limit });
}

function clampInt(raw: string | null, fallback: number, min: number, max: number): number {
  const n = Number.parseInt(raw || "", 10);
  if (!Number.isFinite(n)) return fallback;
  return Math.min(max, Math.max(min, n));
}
