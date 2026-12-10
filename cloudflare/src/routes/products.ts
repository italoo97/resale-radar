import type { Env } from "../env";
import { json } from "../http";
import { supabaseGet } from "../supabase/client";

type ListingRow = {
  id: number;
  variation_id: number;
  site: string;
  url: string;
  title: string;
  image: string | null;
  target_price: number | null;
  last_price: number | null;
  enabled: number;
  created_at: string;
  updated_at: string;
  variations: {
    name: string;
    gtin: string | null;
    product_classes: { id: number; name: string };
  };
};

export async function handleProducts(request: Request, env: Env): Promise<Response> {
  const limit = clampInt(new URL(request.url).searchParams.get("limit"), 200, 1, 1000);
  const rows = await supabaseGet<ListingRow[]>(env, "listings", {
    select:
      "id,variation_id,site,url,title,image,target_price,last_price,enabled,created_at,updated_at," +
      "variations(name,gtin,product_classes(id,name))",
    order: "updated_at.desc",
    limit: String(limit),
  });
  return json(
    rows.map((l) => ({
      id: l.id,
      variation_id: l.variation_id,
      site: l.site,
      url: l.url,
      title: l.title,
      image: l.image,
      target_price: l.target_price,
      last_price: l.last_price,
      enabled: l.enabled,
      created_at: l.created_at,
      updated_at: l.updated_at,
      variation_name: l.variations?.name ?? null,
      gtin: l.variations?.gtin ?? null,
      class_name: l.variations?.product_classes?.name ?? null,
      class_id: l.variations?.product_classes?.id ?? null,
    })),
  );
}

export async function handleHistory(_request: Request, env: Env, listingId: number): Promise<Response> {
  const rows = await supabaseGet<{ price: number; seen_at: string }[]>(env, "price_history", {
    select: "price,seen_at",
    listing_id: `eq.${listingId}`,
    order: "seen_at.asc",
  });
  return json(rows);
}

function clampInt(raw: string | null, fallback: number, min: number, max: number): number {
  const n = Number.parseInt(raw || "", 10);
  if (!Number.isFinite(n)) return fallback;
  return Math.min(max, Math.max(min, n));
}
