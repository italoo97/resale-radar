/**
 * Durable Object stub — CycleScheduler.
 * Mutex/cron reais entram no todo `do-scheduler`; aqui só prova o binding.
 */
import { DurableObject } from "cloudflare:workers";

export class CycleScheduler extends DurableObject {
  async fetch(request: Request): Promise<Response> {
    const url = new URL(request.url);
    if (url.pathname === "/ping" || request.method === "GET") {
      return Response.json({
        ok: true,
        do: "CycleScheduler",
        stub: true,
        id: this.ctx.id.toString(),
      });
    }
    return new Response("CycleScheduler stub — not implemented", { status: 501 });
  }
}
