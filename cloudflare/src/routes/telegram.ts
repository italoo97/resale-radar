import type { Env } from "../env";
import { json } from "../http";
import { recordAlert, shouldSendAlert } from "../telegram/dedupe";
import { sendTelegram } from "../telegram/send";
import { verifyRunnerSignature } from "../telegram/verify";

type AlertBody = {
  text: string;
  listing_id: number;
  buy_price: number;
};

export async function handleTelegramAlert(request: Request, env: Env): Promise<Response> {
  const secret = (env.RUNNER_WEBHOOK_SECRET || "").trim();
  if (!secret) {
    return json({ ok: false, error: "RUNNER_WEBHOOK_SECRET não configurado" }, 503);
  }

  const bodyText = await request.text();
  const ts = request.headers.get("x-ofertas-timestamp") || "";
  const sig = request.headers.get("x-ofertas-signature") || "";
  if (!(await verifyRunnerSignature(secret, ts, bodyText, sig))) {
    return json({ ok: false, error: "assinatura inválida" }, 401);
  }

  let payload: AlertBody;
  try {
    payload = JSON.parse(bodyText) as AlertBody;
  } catch {
    return json({ ok: false, error: "json inválido" }, 400);
  }
  if (!payload.text || payload.listing_id == null || payload.buy_price == null) {
    return json({ ok: false, error: "text, listing_id e buy_price obrigatórios" }, 400);
  }

  const dedupe = await shouldSendAlert(env, Number(payload.listing_id), Number(payload.buy_price));
  if (!dedupe.fresh) {
    return json({
      ok: true,
      sent: false,
      skipped: true,
      reason: "realert_dedupe",
      dedupe,
    });
  }

  const sent = await sendTelegram(env, payload.text);
  if (!sent.ok) {
    return json({ ok: false, sent: false, error: sent.error }, 502);
  }

  await recordAlert(env, Number(payload.listing_id), Number(payload.buy_price));
  return json({ ok: true, sent: true, dedupe });
}
