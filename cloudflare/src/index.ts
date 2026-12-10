/**
 * Worker: API read-only + Cron → Durable Object mutex → webhook do runner.
 */
import { CycleScheduler } from "./scheduler";
import type { Env } from "./env";
import { route } from "./router";
import { forwardTick } from "./routes/scheduler";

export { CycleScheduler };
export type { Env };

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    return route(request, env);
  },

  /** Cron: no máximo um tick por vez (mutex no DO). */
  async scheduled(_event: ScheduledEvent, env: Env, ctx: ExecutionContext): Promise<void> {
    ctx.waitUntil(
      forwardTick(env).then(async (res) => {
        const body = await res.text();
        console.log("cron tick", res.status, body.slice(0, 300));
      }),
    );
  },
};
