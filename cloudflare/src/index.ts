/**
 * Worker hello — smoke de bindings (D1 / R2 / DO).
 * Sem API de negócio, MCP ou sync (todos futuros).
 */
import { CycleScheduler } from "./scheduler";

export { CycleScheduler };

export interface Env {
  DB: D1Database;
  BACKUP: R2Bucket;
  SCHEDULER: DurableObjectNamespace;
  SERVICE: string;
  STAGE: string;
}

function json(data: unknown, status = 200): Response {
  return Response.json(data, { status });
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);
    const path = url.pathname.replace(/\/+$/, "") || "/";

    if (path === "/" || path === "/health") {
      return json({
        ok: true,
        service: env.SERVICE,
        stage: env.STAGE,
        bindings: {
          d1: Boolean(env.DB),
          r2: Boolean(env.BACKUP),
          do: Boolean(env.SCHEDULER),
        },
      });
    }

    if (path === "/smoke/d1") {
      const row = await env.DB.prepare(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='kv'",
      ).first<{ name: string }>();
      return json({ ok: true, kv_table: row?.name === "kv" });
    }

    if (path === "/smoke/do") {
      const id = env.SCHEDULER.idFromName("smoke");
      const stub = env.SCHEDULER.get(id);
      return stub.fetch("https://do/ping");
    }

    if (path === "/smoke/r2") {
      const key = "smoke/hello.txt";
      await env.BACKUP.put(key, "ofertas-scaffold");
      const obj = await env.BACKUP.get(key);
      const text = obj ? await obj.text() : null;
      return json({ ok: true, key, bytes: text?.length ?? 0 });
    }

    return json({ ok: false, error: "not_found" }, 404);
  },
};
