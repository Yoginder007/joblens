"use client";

/* Where the backend is, and whether it is awake. The free one sleeps when nobody is
 * there and needs about a minute to wake up. One loop asks until it answers. */

import { useSyncExternalStore } from "react";

export const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

/** The part of `GET /api/health` that the site uses. */
interface Health {
  active_jobs: number;
  last_refreshed_at: string | null;
  /** Can this server send emails? */
  email_alerts: boolean;
}

export interface Server {
  /** "checking" is the first moment, in which the page looks as usual. "waking" means no
   * answer yet, "down" none for three minutes. We go on asking in both. */
  status: "checking" | "waking" | "ready" | "down";
  /** When we asked first. */
  since: number;
  health: Health | null;
}

const SHOW_WAITING_AFTER_MS = 2_500; // a server that is awake answers sooner
const DOWN_AFTER_MS = 180_000;

const UNKNOWN: Server = { status: "checking", since: 0, health: null };
let server = UNKNOWN;
const listeners = new Set<() => void>();

function update(part: Partial<Server>): void {
  server = { ...server, ...part };
  listeners.forEach((listener) => listener());
}

async function askUntilReady(): Promise<void> {
  update({ since: Date.now() });
  setTimeout(() => server.status === "checking" && update({ status: "waking" }), SHOW_WAITING_AFTER_MS);
  for (;;) {
    try {
      const res = await fetch(`${API_BASE}/api/health`, { cache: "no-store", signal: AbortSignal.timeout(5_000) });
      if (res.ok) return update({ status: "ready", health: await res.json() });
    } catch {} // still asleep
    const down = Date.now() - server.since > DOWN_AFTER_MS;
    if (down && server.status !== "down") update({ status: "down" });
    await new Promise((done) => setTimeout(done, down ? 15_000 : 3_000));
  }
}

let answered: Promise<void> | undefined;

/** Resolves once the server has given its first answer, however long that takes. */
export function whenAwake(): Promise<void> {
  return (answered ??= askUntilReady());
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  void whenAwake();
  return () => listeners.delete(listener);
}

export function useServer(): Server {
  return useSyncExternalStore(subscribe, () => server, () => UNKNOWN);
}
