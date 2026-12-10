import { json } from "./http";
import type { Env } from "./env";

/** Valida X-Token (ou ?token=). Espelha app/api/deps.py. */
export function requireToken(request: Request, env: Env): Response | null {
  const expected = (env.PORTAL_TOKEN || "").trim();
  if (!expected) {
    return null; // sem token configurado: aberto (dev)
  }
  const header = request.headers.get("X-Token") || request.headers.get("x-token") || "";
  const query = new URL(request.url).searchParams.get("token") || "";
  const given = header || query;
  if (!timingSafeEqual(given, expected)) {
    return json({ ok: false, error: "token inválido" }, 401);
  }
  return null;
}

function timingSafeEqual(a: string, b: string): boolean {
  const enc = new TextEncoder();
  const ba = enc.encode(a);
  const bb = enc.encode(b);
  if (ba.length !== bb.length) {
    // compare against self to keep constant-ish work
    let x = 0;
    for (let i = 0; i < ba.length; i++) x |= ba[i] ^ ba[i];
    return false;
  }
  let diff = 0;
  for (let i = 0; i < ba.length; i++) diff |= ba[i] ^ bb[i];
  return diff === 0;
}
