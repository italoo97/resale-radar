/**
 * Worker API read-only (Supabase) + smoke de bindings D1/R2/DO.
 */
import { CycleScheduler } from "./scheduler";
import type { Env } from "./env";
import { route } from "./router";

export { CycleScheduler };
export type { Env };

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    return route(request, env);
  },
};
