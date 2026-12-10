/**
 * Durable Object — mutex de ciclo + disparo do runner.
 * Cron / tick: no máximo 1 ciclo por vez (lock com TTL).
 */
import { DurableObject } from "cloudflare:workers";
import type { Env } from "../env";
import { release, status, tryAcquire, writeLastRun } from "./lock";
import { triggerRunner } from "./webhook";

export class CycleScheduler extends DurableObject<Env> {
  async fetch(request: Request): Promise<Response> {
    const url = new URL(request.url);
    const path = url.pathname.replace(/\/+$/, "") || "/";

    if (request.method === "GET" && (path === "/" || path === "/ping" || path === "/status")) {
      const st = await status(this.ctx.storage);
      return Response.json({ ok: true, do: "CycleScheduler", ...st });
    }

    if (request.method === "POST" && path === "/release") {
      const holder = request.headers.get("x-ofertas-holder") || undefined;
      const ok = await release(this.ctx.storage, holder);
      return Response.json({ ok, released: ok });
    }

    if (request.method === "POST" && path === "/tick") {
      return this.tick();
    }

    return Response.json({ ok: false, error: "not_found" }, { status: 404 });
  }

  /** Entrada do Cron / disparo manual: adquire lock e chama o runner. */
  async tick(): Promise<Response> {
    const ttl = Number.parseInt(this.env.LOCK_TTL_SECONDS || "3300", 10);
    const holder = crypto.randomUUID();
    const { acquired, lock } = await tryAcquire(this.ctx.storage, holder, ttl);

    if (!acquired) {
      const result = {
        ok: true,
        skipped: true,
        reason: "lock_held",
        lock,
      };
      await writeLastRun(this.ctx.storage, {
        at: new Date().toISOString(),
        ok: true,
        skipped: true,
      });
      return Response.json(result);
    }

    const url = (this.env.RUNNER_WEBHOOK_URL || "").trim();
    const secret = (this.env.RUNNER_WEBHOOK_SECRET || "").trim();
    if (!url || !secret) {
      await release(this.ctx.storage, holder);
      const err = {
        ok: false,
        error: "runner_webhook_not_configured",
        hint: "Defina RUNNER_WEBHOOK_URL e RUNNER_WEBHOOK_SECRET",
      };
      await writeLastRun(this.ctx.storage, {
        at: new Date().toISOString(),
        ok: false,
        error: err.error,
      });
      return Response.json(err, { status: 503 });
    }

    const trigger = await triggerRunner({ url, secret, holder });
    await writeLastRun(this.ctx.storage, {
      at: new Date().toISOString(),
      ok: trigger.ok,
      status: trigger.status,
      error: trigger.error,
    });

    // Libera se o runner respondeu rápido; se falhou a rede, TTL cobre overlap.
    if (trigger.ok || (trigger.status !== undefined && trigger.status < 500)) {
      await release(this.ctx.storage, holder);
    }

    // Espelha lock em D1 (ops) — best effort
    try {
      if (this.env.DB) {
        await this.env.DB.prepare(
          `INSERT INTO cycle_locks (id, locked_at, holder) VALUES (?, ?, ?)
           ON CONFLICT(id) DO UPDATE SET locked_at=excluded.locked_at, holder=excluded.holder`,
        )
          .bind("global", lock.locked_at, holder)
          .run();
      }
    } catch {
      /* D1 opcional no tick */
    }

    return Response.json({
      ok: trigger.ok,
      skipped: false,
      holder,
      lock,
      trigger,
    });
  }
}
