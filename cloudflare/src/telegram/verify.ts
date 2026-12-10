/** Verifica HMAC do runner (mesmo esquema do webhook hunt-once). */

export async function verifyRunnerSignature(
  secret: string,
  timestamp: string,
  body: string,
  signatureHeader: string,
  maxSkewSeconds = 300,
): Promise<boolean> {
  if (!secret || !timestamp || !signatureHeader) return false;
  const ts = Date.parse(timestamp);
  if (!Number.isFinite(ts)) return false;
  if (Math.abs(Date.now() - ts) > maxSkewSeconds * 1000) return false;

  const key = await crypto.subtle.importKey(
    "raw",
    new TextEncoder().encode(secret),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["verify"],
  );
  const givenHex = signatureHeader.replace(/^sha256=/, "").trim();
  const given = hexToBytes(givenHex);
  if (!given) return false;
  return crypto.subtle.verify(
    "HMAC",
    key,
    given,
    new TextEncoder().encode(`${timestamp}.${body}`),
  );
}

function hexToBytes(hex: string): ArrayBuffer | null {
  if (!/^[0-9a-fA-F]+$/.test(hex) || hex.length % 2) return null;
  const out = new Uint8Array(hex.length / 2);
  for (let i = 0; i < out.length; i++) {
    out[i] = Number.parseInt(hex.slice(i * 2, i * 2 + 2), 16);
  }
  return out.buffer;
}
