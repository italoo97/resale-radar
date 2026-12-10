import type { Env } from "../env";

export async function sendTelegram(env: Env, text: string): Promise<{ ok: boolean; error?: string }> {
  const token = (env.TELEGRAM_TOKEN || "").trim();
  const chatId = (env.TELEGRAM_CHAT_ID || "").trim();
  if (!token || !chatId) {
    return { ok: false, error: "telegram_not_configured" };
  }
  const res = await fetch(`https://api.telegram.org/bot${token}/sendMessage`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({
      chat_id: chatId,
      text,
      parse_mode: "HTML",
      disable_web_page_preview: false,
    }),
  });
  if (!res.ok) {
    const body = await res.text();
    return { ok: false, error: `telegram ${res.status}: ${body.slice(0, 200)}` };
  }
  return { ok: true };
}
