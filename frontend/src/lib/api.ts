/* All calls to the backend. API.md describes the endpoints; those marked with a
 * lock there take the token of the current login (lib/session.ts). */
import { API_BASE } from "./config";
import type { JobFilters } from "./filters";
import { whenAwake } from "./server";

/** A refused request, in words that can be shown to the person. */
export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

async function refusal(res: Response): Promise<ApiError> {
  const detail = (await res.json().catch(() => null))?.detail;
  // Refused fields come as a list: [{ loc: ["body", "email"], msg: "…" }]
  const message = Array.isArray(detail)
    ? detail.map((d: { loc: string[]; msg: string }) => `${d.loc.at(-1)}: ${d.msg}`).join(". ")
    : detail;
  return new ApiError(message || `The server answered with an error (${res.status}).`, res.status);
}

interface CallOptions {
  method?: "GET" | "POST" | "PATCH" | "DELETE";
  token?: string;
  json?: unknown;
  form?: FormData;
  /** Lets the person cancel. */
  signal?: AbortSignal;
  /** Keep asking while the server doesn't answer. Only for calls that change nothing. */
  patient?: boolean;
}

async function call<T>(path: string, options: CallOptions = {}): Promise<T> {
  const { method, token, json, form, signal, patient } = options;
  const headers: Record<string, string> = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (json !== undefined) headers["Content-Type"] = "application/json";
  const body = json !== undefined ? JSON.stringify(json) : form;

  let giveUpAt = 0;
  for (let pause = 1_500; ; pause = Math.min(pause * 1.7, 8_000)) {
    let res: Response | undefined;
    try {
      res = await fetch(API_BASE + path, { method, headers, signal, body });
    } catch (e) {
      if (signal?.aborted) throw e;
    }
    if (res?.ok) return res.status === 204 ? (undefined as T) : res.json();
    const noAnswer = !res || [502, 503, 504].includes(res.status);
    if (noAnswer && patient && !giveUpAt) {
      await whenAwake(); // on the first visit it may still be starting
      giveUpAt = Date.now() + 90_000; // or it has fallen asleep since
    }
    if (!noAnswer || Date.now() + pause > giveUpAt) {
      if (res) throw await refusal(res);
      throw new Error("Can't reach the server. Please check your connection and try again.");
    }
    await sleep(pause);
  }
}

function sleep(ms: number): Promise<void> {
  return new Promise((done) => setTimeout(done, ms));
}

/* ── Public lists ─────────────────────────────────────────────────────────────
 * Answers are kept for a while, and a question that is on its way isn't asked
 * twice. So going back to a page, or to "Browse", shows it at once. */

const MOST_KEPT = 80;
const kept = new Map<string, { answer: Promise<unknown>; until: number }>();

function publicGet<T>(path: string, keepForS: number): Promise<T> {
  const known = kept.get(path);
  if (known && known.until > Date.now()) return known.answer as Promise<T>;

  const answer = call<T>(path, { patient: true });
  const entry = { answer, until: Infinity };
  kept.delete(path);
  kept.set(path, entry);
  if (kept.size > MOST_KEPT) kept.delete(kept.keys().next().value!); // the oldest one
  answer.then(
    () => { entry.until = Date.now() + keepForS * 1000; },
    () => { if (kept.get(path) === entry) kept.delete(path); }
  );
  return answer;
}

// ── Types ────────────────────────────────────────────────────────────────────

/** A person who has just signed up, logged in or started a guest visit. */
export interface NewLogin {
  id: string;
  email: string;
  full_name: string;
  access_token: string;
}

export interface Resume {
  id: string;
  file_name: string;
  status: "pending" | "processing" | "embedding" | "ready" | "failed";
  /** Why it failed, written for the person. */
  error?: string | null;
  created_at: string;
  /** What we read from it. */
  parsed_data?: Profile | null;
}

export interface Profile {
  current_title?: string | null;
  total_years_experience?: number | null;
  technical_skills?: { category: string; skills: string[] }[];
  /** "regex": only simple rules could read it, so skills may be missing. */
  parser?: string;
}

/** A job in a list. Whatever the posting doesn't say is null. */
export interface JobSummary {
  id: string;
  title: string;
  company: string;
  location: string | null;
  summary: string | null;
  role_category: string | null;
  technical_skills: string[];
  required_experience_years: number | null;
  work_model: string | null;
  job_type: string | null;
  salary_min: string | null;
  salary_max: string | null;
  salary_currency: string | null;
  source: string;
  job_url: string | null;
  posted_date: string | null;
  /** When we first saw it. */
  scraped_at: string;
  is_active: boolean;
}

export interface JobDetail extends JobSummary {
  description: string;
}

export interface Match extends JobSummary {
  match_score: number;
  /** How close the texts are, in percent. null when we can't tell yet. */
  semantic_similarity: number | null;
  skill_match_percentage: number;
  matched_skills: { skill: string; found_in_resume: boolean }[];
  /** The score in words. */
  reasoning: string;
}

export interface Matches {
  resume_id: string;
  /** All of them, also those that aren't loaded yet. */
  total_eligible: number;
  eligible_jobs: Match[];
}

/** Number of jobs for each choice of a filter. */
export interface Counts {
  work_model: Record<string, number>;
  job_types: Record<string, number>;
  roles: Record<string, number>;
  sources: Record<string, number>;
  /** By years, and "unknown". */
  experience: Record<string, number>;
  /** "24h", "3d", "7d", "14d", "30d" and "90d". */
  posted_within: Record<string, number>;
}

export interface JobPage {
  total: number;
  jobs: JobSummary[];
  facets: Counts | null;
}

/** What the open jobs offer to choose from. */
export interface SearchOptions {
  places: { name: string; also: string[]; jobs: number }[];
  companies: string[];
  keywords: string[];
  roles: string[];
}

export interface Portal {
  company: string;
  group: "india" | "global" | "aggregator";
  /** Open ones. */
  jobs: number;
}

export interface Alert {
  id: string;
  filters: JobFilters;
  min_score: number;
  frequency: "daily" | "weekly";
  channel: "email" | "webhook";
  destination: string | null;
  /** False until the person has clicked the link in our email. */
  confirmed: boolean;
}

// ── People ───────────────────────────────────────────────────────────────────

/** Start a visit without a password. */
export function startGuestVisit(email: string, fullName: string): Promise<NewLogin> {
  return call("/api/candidates", { method: "POST", json: { email, full_name: fullName } });
}

/** Create an account. With the token of a guest visit, its résumé and alerts move along. */
export function signup(email: string, fullName: string, password: string, guestToken?: string): Promise<NewLogin> {
  return call("/api/auth/signup", {
    method: "POST", token: guestToken, json: { email, full_name: fullName, password },
  });
}

export function login(email: string, password: string): Promise<NewLogin> {
  return call("/api/auth/login", { method: "POST", json: { email, password } });
}

export function logout(token: string): Promise<void> {
  return call("/api/auth/logout", { method: "POST", token });
}

/** Ask for an email with a link. The answer is the same when nobody has this address. */
export function forgotPassword(email: string): Promise<void> {
  return call("/api/auth/forgot-password", { method: "POST", json: { email } });
}

/** Delete the account or guest visit, with its résumés and alerts. */
export function deletePerson(token: string): Promise<void> {
  return call("/api/candidates/me", { method: "DELETE", token });
}

// ── Résumés ──────────────────────────────────────────────────────────────────

export function uploadResume(token: string, file: File, signal?: AbortSignal): Promise<Resume> {
  const form = new FormData();
  form.append("file", file);
  return call("/api/resumes/upload", { method: "POST", token, form, signal });
}

/** The person's résumés, newest first. */
export function listResumes(token: string): Promise<Resume[]> {
  return call("/api/resumes", { token, patient: true });
}

/** The person knows better than our reader. null: "I'd rather not say". */
export function correctYears(token: string, resumeId: string, years: number | null): Promise<Resume> {
  return call(`/api/resumes/${resumeId}`, { method: "PATCH", token, json: { total_years_experience: years } });
}

/** Follow a new résumé until it has been read. */
export async function waitForResume(
  token: string,
  resumeId: string,
  onStatus: (status: Resume["status"]) => void,
  signal?: AbortSignal
): Promise<Resume> {
  const giveUpAt = Date.now() + 300_000;
  // One open connection where possible. The questions below fetch the outcome,
  // and take over if the connection breaks.
  await followStream(token, resumeId, onStatus, signal).catch(() => {});

  for (let failures = 0; Date.now() < giveUpAt; await sleep(1_500)) {
    try {
      const resume = await call<Resume>(`/api/resumes/${resumeId}`, { token, signal });
      failures = 0;
      onStatus(resume.status);
      if (resume.status === "ready") return resume;
      if (resume.status === "failed") throw new ApiError(resume.error || "We couldn't read this résumé.", 422);
    } catch (e) {
      // A short hiccup is no reason to give up, a clear "no" is.
      if (signal?.aborted || (e instanceof ApiError && e.status < 500) || ++failures > 3) throw e;
    }
  }
  throw new Error("Reading your résumé takes longer than usual. It goes on without you: come back in a few minutes.");
}

async function followStream(
  token: string,
  resumeId: string,
  onStatus: (status: Resume["status"]) => void,
  signal?: AbortSignal
) {
  // Not EventSource: it can't send headers, and a token in the address ends up in logs.
  const res = await fetch(`${API_BASE}/api/resumes/${resumeId}/stream`, {
    headers: { Authorization: `Bearer ${token}` },
    signal,
  });
  if (!res.ok || !res.body) return;
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  for (let buffer = ""; ; ) {
    const { done, value } = await reader.read();
    if (done) return;
    const events = (buffer + value).split("\n\n");
    buffer = events.pop() ?? "";
    for (const event of events) onStatus(JSON.parse(event.replace(/^data: /, "")).status);
  }
}

// ── Jobs ─────────────────────────────────────────────────────────────────────

/** One page of open jobs. The query is that of `GET /api/jobs/search`. */
export function searchJobs(query: string): Promise<JobPage> {
  return publicGet(`/api/jobs/search?${query}`, 60);
}

/** One job with its full text, also when it is already closed. */
export function getJob(id: string): Promise<JobDetail> {
  return publicGet(`/api/jobs/${id}`, 300);
}

export function getSearchOptions(): Promise<SearchOptions> {
  return publicGet("/api/jobs/options", 300);
}

/** Our sources, with the number of their open jobs. */
export function getPortals(): Promise<Portal[]> {
  return publicGet("/api/portals", 300);
}

/** The jobs that fit a résumé, best first. The query is that of `GET /api/jobs/eligible`. */
export function getMatches(token: string, query: string): Promise<Matches> {
  return call(`/api/jobs/eligible?${query}`, { token, patient: true });
}

// ── Alerts ───────────────────────────────────────────────────────────────────

export type NewAlert = Pick<Alert, "filters" | "min_score" | "frequency"> & { resume_id: string };

export function createAlert(token: string, alert: NewAlert): Promise<Alert> {
  return call("/api/subscriptions", { method: "POST", token, json: alert });
}

export function listAlerts(token: string): Promise<Alert[]> {
  return call("/api/subscriptions", { token, patient: true });
}

export function stopAlert(token: string, id: string): Promise<void> {
  return call(`/api/subscriptions/${id}`, { method: "DELETE", token });
}

// ── Links from our emails ────────────────────────────────────────────────────

export function stopAlertFromEmail(secret: string): Promise<void> {
  return call(`/api/subscriptions/stop?token=${encodeURIComponent(secret)}`, { method: "POST" });
}

export function confirmEmail(linkToken: string): Promise<void> {
  return call("/api/auth/confirm-email", { method: "POST", json: { token: linkToken } });
}

/** Set a new password with the token of the link, and log in. */
export function resetPassword(linkToken: string, password: string): Promise<NewLogin> {
  return call("/api/auth/reset-password", { method: "POST", json: { token: linkToken, password } });
}

/** Send the link for confirming the address again. */
export function sendConfirmation(token: string): Promise<void> {
  return call("/api/auth/confirm-email/send", { method: "POST", token });
}
