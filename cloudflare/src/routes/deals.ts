import type { Env } from "../env";
import { json } from "../http";
import { supabaseGet } from "../supabase/client";

type DealRow = {
  id: number;
  listing_id: number;
  variation_id: number | null;
  buy_price: number;
  best_channel: string | null;
  market_price: number | null;
  profit: number | null;
  margin: number | null;
  details: string | null;
  alerted: number;
  created_at: string;
  listings: {
    title: string;
    url: string;
    site: string;
    image: string | null;
    variations: {
      name: string;
      product_classes: { name: string };
    };
  } | null;
};

export async function handleDeals(request: Request, env: Env): Promise<Response> {
  const url = new URL(request.url);
  const onlyGood = url.searchParams.get("only_good") !== "false";
  const limit = clampInt(url.searchParams.get("limit"), 100, 1, 500);

  const query: Record<string, string> = {
    select:
      "id,listing_id,variation_id,buy_price,best_channel,market_price,profit,margin,details,alerted,created_at," +
      "listings(title,url,site,image,variations(name,product_classes(name)))",
    order: "created_at.desc",
    limit: String(limit),
  };
  if (onlyGood) query.alerted = "eq.1";

  const rows = await supabaseGet<DealRow[]>(env, "deals", query);
  const out = rows.map((d) => {
    let details: unknown = {};
    try {
      details = JSON.parse(d.details || "{}");
    } catch {
      details = {};
    }
    const l = d.listings;
    const v = l?.variations;
    return {
      id: d.id,
      listing_id: d.listing_id,
      variation_id: d.variation_id,
      buy_price: d.buy_price,
      best_channel: d.best_channel,
      market_price: d.market_price,
      profit: d.profit,
      margin: d.margin,
      details,
      alerted: d.alerted,
      created_at: d.created_at,
      title: l?.title ?? null,
      url: l?.url ?? null,
      site: l?.site ?? null,
      image: l?.image ?? null,
      variation_name: v?.name ?? null,
      class_name: v?.product_classes?.name ?? null,
    };
  });
  return json(out);
}

function clampInt(raw: string | null, fallback: number, min: number, max: number): number {
  const n = Number.parseInt(raw || "", 10);
  if (!Number.isFinite(n)) return fallback;
  return Math.min(max, Math.max(min, n));
}
