import { signBody, signatureHeader } from "./hmac";

export type TriggerResult = {
  ok: boolean;
  skipped?: boolean;
  status?: number;
  error?: string;
  body?: string;
};

/** Dispara o runner via webhook assinado (no máximo quem já tem o lock). */
export async function triggerRunner(opts: {
  url: string;
  secret: string;
  holder: string;
}): Promise<TriggerResult> {
  const timestamp = new Date().toISOString();
  const payload = JSON.stringify({
    action: "hunt-once",
    holder: opts.holder,
    triggered_at: timestamp,
  });
  const hex = await signBody(opts.secret, timestamp, payload);
  try {
    const res = await fetch(opts.url, {
      method: "POST",
      headers: {
        "content-type": "application/json",
        "x-ofertas-timestamp": timestamp,
        "x-ofertas-signature": signatureHeader(hex),
        "x-ofertas-holder": opts.holder,
      },
      body: payload,
    });
    const text = await res.text();
    return {
      ok: res.ok,
      status: res.status,
      body: text.slice(0, 500),
      error: res.ok ? undefined : text.slice(0, 200),
    };
  } catch (e) {
    return { ok: false, error: e instanceof Error ? e.message : String(e) };
  }
}
