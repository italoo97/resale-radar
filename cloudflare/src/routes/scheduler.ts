import type { Env } from "../env";
import { json } from "../http";

const DO_NAME = "global";

function stub(env: Env) {
  return env.SCHEDULER.get(env.SCHEDULER.idFromName(DO_NAME));
}

/** Cron / internal: encaminha tick ao Durable Object singleton. */
export async function forwardTick(env: Env): Promise<Response> {
  return stub(env).fetch("https://scheduler/tick", { method: "POST" });
}

export async function handleSchedulerStatus(env: Env): Promise<Response> {
  const res = await stub(env).fetch("https://scheduler/status");
  const data = await res.json();
  return json(data, res.status);
}

export async function handleSchedulerTick(env: Env): Promise<Response> {
  const res = await forwardTick(env);
  const data = await res.json();
  return json(data, res.status);
}
