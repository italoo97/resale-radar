/** Retenção no R2: mantém os N stamps mais recentes sob `backups/`. */
import type { Env } from "../env";

export type RetentionResult = {
  ok: boolean;
  kept: string[];
  deleted: string[];
};

export async function applyR2Retention(env: Env): Promise<RetentionResult> {
  const keep = Math.max(1, Number.parseInt(env.BACKUP_RETAIN_COUNT || "7", 10) || 7);
  const prefix = (env.BACKUP_PREFIX || "backups").replace(/\/+$/, "") + "/";
  const listed = await env.BACKUP.list({ prefix, limit: 1000 });

  const byStamp = new Map<string, string[]>();
  for (const obj of listed.objects) {
    const rest = obj.key.slice(prefix.length);
    const stamp = rest.split("/")[0];
    if (!stamp || !rest.includes("/")) continue;
    const arr = byStamp.get(stamp) || [];
    arr.push(obj.key);
    byStamp.set(stamp, arr);
  }

  const stamps = [...byStamp.keys()].sort().reverse();
  const kept = stamps.slice(0, keep);
  const drop = stamps.slice(keep);
  const deleted: string[] = [];
  for (const stamp of drop) {
    for (const key of byStamp.get(stamp) || []) {
      await env.BACKUP.delete(key);
      deleted.push(key);
    }
  }
  return { ok: true, kept, deleted };
}
