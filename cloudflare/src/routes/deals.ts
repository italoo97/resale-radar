import type { Env } from "../env";
import { json } from "../http";
import { supabaseGet } from "../supabase/client";

type QuoteRow = {
  channel: string;
  median_price_cents: number;
  net_cents: number;
  profit_cents: number;
  margin_bp: number;
  samples: number;
  best_url: string | null;
};

type DealRow = {
  id: number;
  variation_id: number;
  buy_price_cents: number;
  reason_code: string;
  reason: string;
  normal_price_cents: number | null;
  min_price_cents: number | null;
  market_price_cents: number | null;
  alert_status: string;
  alerted_at: string | null;
  created_at: string;
  market_quotes: QuoteRow[];
  variations: {
    product_id: number;
    name: string;
    title: string;
    url: string;
    store: string;
    image_url: string | null;
    products: { name: string } | null;
  } | null;
};

const brl = (cents: number | null | undefined) => (cents == null ? null : cents / 100);

/** Mesmo formato de `deal_to_dict` (app/database/repository.py). */
export async function handleDeals(request: Request, env: Env): Promise<Response> {
  const url = new URL(request.url);
  const onlyGood = url.searchParams.get("only_good") !== "false";
  const limit = clampInt(url.searchParams.get("limit"), 100, 1, 500);

  const query: Record<string, string> = {
    select:
      "id,variation_id,buy_price_cents,reason_code,reason,normal_price_cents,min_price_cents," +
      "market_price_cents,alert_status,alerted_at,created_at," +
      "market_quotes(channel,median_price_cents,net_cents,profit_cents,margin_bp,samples,best_url)," +
      "variations(product_id,name,title,url,store,image_url,products(name))",
    order: "created_at.desc",
    limit: String(limit),
  };
  if (onlyGood) query.alert_status = "eq.sent";

  const rows = await supabaseGet<DealRow[]>(env, "deals", query);
  return json(
    rows.map((d) => {
      const v = d.variations;
      const quotes = [...(d.market_quotes || [])].sort((a, b) => b.profit_cents - a.profit_cents);
      const best = quotes[0];
      return {
        id: d.id,
        variation_id: d.variation_id,
        product_id: v?.product_id ?? null,
        product_name: v?.products?.name ?? null,
        variation_name: v?.name ?? null,
        title: v?.title ?? null,
        url: v?.url ?? null,
        store: v?.store ?? null,
        image_url: v?.image_url ?? null,
        buy_price: brl(d.buy_price_cents),
        reason_code: d.reason_code,
        reason: d.reason,
        normal_price: brl(d.normal_price_cents),
        min_price: brl(d.min_price_cents),
        market_price: brl(d.market_price_cents),
        best_channel: best?.channel ?? null,
        resale_price: brl(best?.median_price_cents),
        profit: brl(best?.profit_cents),
        margin: best ? best.margin_bp / 10000 : null,
        alert_status: d.alert_status,
        alerted_at: d.alerted_at,
        created_at: d.created_at,
        quotes: quotes.map((q) => ({
          channel: q.channel,
          median_price: brl(q.median_price_cents),
          net: brl(q.net_cents),
          profit: brl(q.profit_cents),
          margin: q.margin_bp / 10000,
          samples: q.samples,
          best_url: q.best_url,
        })),
      };
    }),
  );
}

function clampInt(raw: string | null, fallback: number, min: number, max: number): number {
  const n = Number.parseInt(raw || "", 10);
  if (!Number.isFinite(n)) return fallback;
  return Math.min(max, Math.max(min, n));
}
