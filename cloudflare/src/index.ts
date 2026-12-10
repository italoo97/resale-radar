/**
 * Worker: API + Cron hunt + retenção R2 diária.
 */
import { CycleScheduler } from "./scheduler";
import type { Env } from "./env";
import { route } from "./router";
import { forwardTick } from "./routes/scheduler";
import { runBackupRetention } from "./routes/backup";

export { CycleScheduler };
export type { Env };

const RETENTION_CRON = "15 3 * * *";

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    return route(request, env);
  },

  async scheduled(event: ScheduledEvent, env: Env, ctx: ExecutionContext): Promise<void> {
    if (event.cron === RETENTION_CRON) {
      ctx.waitUntil(
        runBackupRetention(env).then((r) => {
          console.log("r2 retention", JSON.stringify(r));
        }),
      );
      return;
    }
    ctx.waitUntil(
      forwardTick(env).then(async (res) => {
        const body = await res.text();
        console.log("cron tick", res.status, body.slice(0, 300));
      }),
    );
  },
};
