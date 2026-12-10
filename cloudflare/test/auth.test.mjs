/**
 * Smoke unitário do auth (sem wrangler).
 * node --test test/auth.test.mjs
 */
import assert from "node:assert/strict";
import { describe, it } from "node:test";

function timingSafeEqual(a, b) {
  const enc = new TextEncoder();
  const ba = enc.encode(a);
  const bb = enc.encode(b);
  if (ba.length !== bb.length) return false;
  let diff = 0;
  for (let i = 0; i < ba.length; i++) diff |= ba[i] ^ bb[i];
  return diff === 0;
}

function requireToken(request, env) {
  const expected = (env.PORTAL_TOKEN || "").trim();
  if (!expected) return { status: 503 };
  const header = request.headers.get("X-Token") || "";
  const query = new URL(request.url).searchParams.get("token") || "";
  const given = header || query;
  if (!timingSafeEqual(given, expected)) {
    return { status: 401 };
  }
  return null;
}

function requireBackupSecret(env) {
  const secret = (env.RUNNER_WEBHOOK_SECRET || "").trim();
  if (!secret) return { status: 503 };
  return null;
}

describe("X-Token auth", () => {
  it("503 quando PORTAL_TOKEN vazio", () => {
    const req = new Request("https://x/api/deals");
    assert.equal(requireToken(req, {}).status, 503);
  });

  it("aceita header X-Token", () => {
    const req = new Request("https://x/api/deals", { headers: { "X-Token": "s3" } });
    assert.equal(requireToken(req, { PORTAL_TOKEN: "s3" }), null);
  });

  it("aceita ?token= (removido no item 3)", () => {
    const req = new Request("https://x/api/deals?token=s3");
    assert.equal(requireToken(req, { PORTAL_TOKEN: "s3" }), null);
  });

  it("rejeita token errado", () => {
    const req = new Request("https://x/api/deals", { headers: { "X-Token": "nope" } });
    assert.equal(requireToken(req, { PORTAL_TOKEN: "s3" }).status, 401);
  });
});

describe("backup retain auth", () => {
  it("503 quando RUNNER_WEBHOOK_SECRET vazio", () => {
    assert.equal(requireBackupSecret({}).status, 503);
  });
});
