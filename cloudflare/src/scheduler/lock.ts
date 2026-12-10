/** Estado de mutex no storage do Durable Object. */

export type LockState = {
  holder: string;
  locked_at: string;
  expires_at: string;
};

export type SchedulerStatus = {
  locked: boolean;
  lock: LockState | null;
  last_run: {
    at: string;
    ok: boolean;
    status?: number;
    skipped?: boolean;
    error?: string;
  } | null;
};

const LOCK_KEY = "cycle_lock";
const LAST_RUN_KEY = "last_run";

export async function readLock(storage: DurableObjectStorage): Promise<LockState | null> {
  return (await storage.get<LockState>(LOCK_KEY)) ?? null;
}

export async function readLastRun(
  storage: DurableObjectStorage,
): Promise<SchedulerStatus["last_run"]> {
  return (await storage.get(LAST_RUN_KEY)) ?? null;
}

export function isLockActive(lock: LockState | null, now = new Date()): boolean {
  if (!lock) return false;
  return Date.parse(lock.expires_at) > now.getTime();
}

export async function tryAcquire(
  storage: DurableObjectStorage,
  holder: string,
  ttlSeconds: number,
  now = new Date(),
): Promise<{ acquired: boolean; lock: LockState }> {
  const current = await readLock(storage);
  if (isLockActive(current, now)) {
    return { acquired: false, lock: current! };
  }
  const locked_at = now.toISOString();
  const expires_at = new Date(now.getTime() + ttlSeconds * 1000).toISOString();
  const lock: LockState = { holder, locked_at, expires_at };
  await storage.put(LOCK_KEY, lock);
  return { acquired: true, lock };
}

export async function release(
  storage: DurableObjectStorage,
  holder?: string,
): Promise<boolean> {
  const current = await readLock(storage);
  if (!current) return true;
  if (holder && current.holder !== holder) return false;
  await storage.delete(LOCK_KEY);
  return true;
}

export async function writeLastRun(
  storage: DurableObjectStorage,
  last: NonNullable<SchedulerStatus["last_run"]>,
): Promise<void> {
  await storage.put(LAST_RUN_KEY, last);
}

export async function status(storage: DurableObjectStorage): Promise<SchedulerStatus> {
  const lock = await readLock(storage);
  return {
    locked: isLockActive(lock),
    lock: isLockActive(lock) ? lock : null,
    last_run: await readLastRun(storage),
  };
}
