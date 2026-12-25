/* The current login: an account, or a guest visit without a password. It is kept
 * in localStorage, so it survives a reload and is shared between tabs.
 *
 * A script injected into the page could read the token. The content policy in
 * next.config.ts limits where such a script could send it, and a login ends
 * after 30 days or when the person signs out. */
import { useSyncExternalStore } from "react";
import { logout, type NewLogin } from "@/lib/api";

const KEY = "jobmatch.session"; // the project's old name; a new one would sign everybody out

export interface Session {
  token: string;
  candidateId: string;
  email: string;
  fullName: string;
  /** The résumé read last, to go on with it later. */
  resumeId?: string;
  /** False for a guest visit. */
  account: boolean;
}

let stored: string | null = null;
let session: Session | null = null;
let memory: string | null = null; // used when the browser blocks storage
const listeners = new Set<() => void>();

export function getSession(): Session | null {
  let now = memory;
  try {
    now ??= window.localStorage.getItem(KEY);
  } catch {}
  if (now !== stored) {
    stored = now;
    // React needs the same object for as long as nothing has changed.
    session = now ? parse(now) : null;
  }
  return session;
}

function parse(text: string): Session | null {
  try {
    return JSON.parse(text);
  } catch {
    return null;
  }
}

export function setSession(next: Session | null): void {
  const text = next && JSON.stringify(next);
  memory = null;
  try {
    if (text) window.localStorage.setItem(KEY, text);
    else window.localStorage.removeItem(KEY);
  } catch {
    memory = text;
  }
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  window.addEventListener("storage", listener); // signed in or out in another tab
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", listener);
  };
}

export function useSession(): Session | null {
  return useSyncExternalStore(subscribe, getSession, () => null);
}

/** Keep a login the server has just given out. */
export function saveLogin(login: NewLogin, account: boolean): Session {
  const before = getSession();
  const next: Session = {
    token: login.access_token,
    candidateId: login.id,
    email: login.email,
    fullName: login.full_name,
    account,
    resumeId: before?.candidateId === login.id ? before.resumeId : undefined,
  };
  setSession(next);
  return next;
}

export function signOut(): void {
  const token = getSession()?.token;
  setSession(null);
  // Offline it stays valid on the server, but nobody has it any more.
  if (token) logout(token).catch(() => {});
}
