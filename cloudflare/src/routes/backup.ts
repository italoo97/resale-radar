import type { Env } from "../env";
import { json } from "../http";
import { applyR2Retention } from "../backup/retention";
import { verifyRunnerSignature } from "../telegram/verify";

/** POST /internal/backup/retain — HMAC do runner (opcional se secret vazio). */
export async function handleBackupRetain(request: Request, env: Env): Promise<Response> {
  const secret = (env.RUNNER_WEBHOOK_SECRET || "").trim();
  const bodyText = await request.text();
  if (secret) {
    const ts = request.headers.get("x-ofertas-timestamp") || "";
    const sig = request.headers.get("x-ofertas-signature") || "";
    if (!(await verifyRunnerSignature(secret, ts, bodyText || "{}", sig))) {
      return json({ ok: false, error: "assinatura inválida" }, 401);
    }
  }
  const result = await applyR2Retention(env);
  return json({ ok: true, ...result });
}

export async function runBackupRetention(env: Env) {
  return applyR2Retention(env);
}
