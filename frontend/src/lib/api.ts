/* All calls to the backend. API.md describes the endpoints; those marked with a
 * lock there take the token of the current login (lib/session.ts). */

export const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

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
  method?: "GET" | "POST" | "DELETE";
  token?: string;
  json?: unknown;
  form?: FormData;
  /** Lets the person cancel. */
  signal?: AbortSignal;
}

/** One call that needs a login or changes something. Public lists use publicGet. */
async function call<T>(path: string, { method, token, json, form, signal }: CallOptions = {}): Promise<T> {
  const headers: Record<string, string> = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (json !== undefined) headers["Content-Type"] = "application/json";
  let res: Response;
  try {
    res = await fetch(API_BASE + path, {
      method, headers, signal, body: json !== undefined ? JSON.stringify(json) : form,
    });
  } catch (e) {
    if (signal?.aborted) throw e;
    throw new Error("Can't reach the server. Please check your connection and try again.");
  }
  if (!res.ok) throw await refusal(res);
  return res.status === 204 ? (undefined as T) : res.json();
}

/* ── Client-side GET cache + in-flight dedupe ──────────────────────────────────
 * Public, idempotent GETs (job search, filter options, boards…) are cached in
 * memory with a short TTL and deduped while in flight. This is what makes tab
 * switches feel instant: returning to Browse after the Match flow no longer
 * re-fetches page 0 + facets, and the filter-option catalogue (requested by both
 * the match and browse filter UIs) is fetched once and shared. Authenticated /
 * mutating endpoints deliberately bypass this. */
interface CacheEntry<T> {
  value: T;
  expires: number;
}
const _cache = new Map<string, CacheEntry<unknown>>();
const _inflight = new Map<string, Promise<unknown>>();
// Bounded: distinct search-param combos accumulate over a long session.
const _CACHE_MAX_ENTRIES = 80;

async function cachedGet<T>(key: string, ttlMs: number, fetcher: () => Promise<T>): Promise<T> {
  const now = Date.now();
  const hit = _cache.get(key) as CacheEntry<T> | undefined;
  if (hit && hit.expires > now) return hit.value;

  const flying = _inflight.get(key) as Promise<T> | undefined;
  if (flying) return flying;

  const p = fetcher()
    .then((value) => {
      if (_cache.size >= _CACHE_MAX_ENTRIES) {
        // Map preserves insertion order — drop the oldest entry.
        const oldest = _cache.keys().next().value;
        if (oldest !== undefined) _cache.delete(oldest);
      }
      _cache.set(key, { value, expires: Date.now() + ttlMs });
      return value;
    })
    .finally(() => {
      _inflight.delete(key);
    });
  _inflight.set(key, p);
  return p;
}

/* ── Cold-start-aware fetch for public GETs ────────────────────────────────────
 * The free-tier backend sleeps when idle; the first requests of a session hit
 * a server that's still booting (network errors / 502-504 from the proxy).
 * Retrying idempotent GETs with backoff means content pops in by itself the
 * moment the backend wakes — no manual refresh. Mutating/authenticated calls
 * deliberately do NOT retry (they run after the app is interactive). */
const _RETRYABLE_STATUS = new Set([502, 503, 504]);

async function publicGet<T>(path: string, retryForMs = 90_000): Promise<T> {
  const deadline = Date.now() + retryForMs;
  let delay = 1_500;
  for (;;) {
    let res: Response | null = null;
    try {
      res = await fetch(API_BASE + path);
    } catch {
      res = null; // network error — offline or cold start
    }
    if (res?.ok) return res.json();
    if (res && !_RETRYABLE_STATUS.has(res.status)) throw await refusal(res);
    if (Date.now() + delay >= deadline) {
      throw new Error("Server unreachable — it may still be waking up. Please retry in a moment.");
    }
    await sleep(delay);
    delay = Math.min(delay * 1.7, 8_000);
  }
}

// ── Types ────────────────────────────────────────────────────────────────────

/** A person who has just signed up, logged in or started a guest visit. */
export interface NewLogin {
  id: string;
  email: string;
  full_name: string;
  created_at: string;
  access_token: string;
}

export interface Resume {
  id: string;
  file_name: string;
  status: "pending" | "processing" | "embedding" | "ready" | "failed";
  /** Why it failed, written for the person. */
  error?: string | null;
  created_at: string;
}

export interface MatchedSkill {
  skill: string;
  found_in_resume: boolean;
  required: boolean;
}

export interface EligibleJob {
  job_id: string;
  title: string;
  company: string;
  description: string | null;
  source: string | null;
  location: string | null;
  required_experience_years: number | null;
  technical_skills: string[] | null;
  job_url: string | null;
  match_score: number;
  reasoning: string;
  semantic_similarity: number | null;
  skill_match_percentage: number;
  matched_skills: MatchedSkill[];
  work_model: string | null;
  industry: string | null;
  job_type: string | null;
  role_category: string | null;
}

export interface EligibleJobsResponse {
  resume_id: string;
  candidate_experience_years: number | null;
  total_eligible: number;
  eligible_jobs: EligibleJob[];
}

export interface SearchFilters {
  location?: string;
  title_keyword?: string;
  experience_min?: number;
  max_experience?: number;
  work_model?: string;
  job_type?: string;
  roles?: string[];
  posted_within_days?: number;
  sources?: string[];
  match_mode?: "semantic" | "direct";
}

export interface FacetCounts {
  work_model: Record<string, number>;
  experience_ranges: Record<string, number>;
  industries: Record<string, number>;
  job_types: Record<string, number>;
  posted_within: Record<string, number>;
  sources: Record<string, number>;
  roles: Record<string, number>;
}

export interface RecentJob {
  id: string;
  title: string;
  company: string;
  description: string;
  required_experience_years: number | null;
  technical_skills: string[] | null;
  salary_min: number | null;
  salary_max: number | null;
  location: string | null;
  job_url: string | null;
  source: string;
  source_id: string;
  posted_date: string | null;
  scraped_at: string | null;
  is_active: boolean;
  is_remote?: boolean;
  work_model?: string | null;
  industry?: string | null;
  company_rating?: number | null;
  company_size?: string | null;
  job_type?: string | null;
  role_category?: string | null;
}

export interface SearchV2Response {
  total: number;
  jobs: RecentJob[];
  facets: FacetCounts | null;
}

export interface SearchV2Filters {
  q?: string;
  location?: string;
  work_model?: string;
  salary_min?: number;
  salary_max?: number;
  experience_min?: number;
  experience_max?: number;
  posted_within_days?: number;
  industry?: string;
  job_type?: string;
  roles?: string[];
  sources?: string[];
  companies?: string[];
  sort_by?: "relevance" | "date" | "salary";
  include_facets?: boolean;
  limit?: number;
  offset?: number;
}

export interface Subscription {
  id: string;
  resume_id: string;
  filters: Record<string, unknown>;
  min_score: number;
  frequency: string;
  channel: string;
  destination: string | null;
  is_active: boolean;
  last_run_at: string | null;
  created_at: string;
}

export interface SubscriptionCreate {
  resume_id: string;
  filters?: {
    location?: string;
    title_keyword?: string;
    work_model?: string;
    sources?: string[];
  };
  min_score?: number;
  frequency?: "instant" | "daily" | "weekly";
  channel?: "email" | "webhook";
  destination?: string;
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

// ── Résumés ──────────────────────────────────────────────────────────────────

export function uploadResume(token: string, file: File, signal?: AbortSignal): Promise<Resume> {
  const form = new FormData();
  form.append("file", file);
  return call("/api/resumes/upload", { method: "POST", token, form, signal });
}

/** The person's résumés, newest first. */
export function listResumes(token: string): Promise<Resume[]> {
  return call("/api/resumes", { token });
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

function sleep(ms: number): Promise<void> {
  return new Promise((done) => setTimeout(done, ms));
}

// ── Matching ─────────────────────────────────────────────────────────────────

export function getEligibleJobs(
  token: string,
  resumeId: string,
  filters: SearchFilters,
  signal?: AbortSignal
): Promise<EligibleJobsResponse> {
  const params = new URLSearchParams({ resume_id: resumeId });
  if (filters.location) params.set("location", filters.location);
  if (filters.title_keyword) params.set("title_keyword", filters.title_keyword);
  if (filters.experience_min !== undefined) params.set("experience_min", String(filters.experience_min));
  if (filters.max_experience !== undefined) params.set("max_experience", String(filters.max_experience));
  if (filters.work_model) params.set("work_model", filters.work_model);
  if (filters.job_type) params.set("job_type", filters.job_type);
  if (filters.roles?.length) params.set("roles", filters.roles.join(","));
  if (filters.posted_within_days !== undefined) params.set("posted_within_days", String(filters.posted_within_days));
  if (filters.sources?.length) params.set("sources", filters.sources.join(","));
  if (filters.match_mode) params.set("match_mode", filters.match_mode);

  return call(`/api/jobs/eligible?${params}`, { token, signal });
}

// ── Browse (public) ──────────────────────────────────────────────────────────

export interface Portal {
  company: string;
  careers_url: string;
  live: boolean;
  ats: string;
  group: "india" | "global" | "aggregator";
}

export function getPortals(): Promise<Portal[]> {
  return cachedGet("portals", 300_000, () => publicGet("/api/portals"));
}

export interface FilterOptions {
  locations: string[];
  countries: string[];
  industries: string[];
  titles: string[];
  companies: string[];
  sources: string[];
  work_models: string[];
  job_types: string[];
  roles: string[];
}

export function getFilterOptions(): Promise<FilterOptions> {
  // The catalogue changes only when ingestion runs, and both the match and
  // browse filter UIs request it — cache it for several minutes and share it.
  return cachedGet("filter-options", 300_000, () => publicGet("/api/jobs/options"));
}

export function searchJobs(filters: SearchV2Filters): Promise<SearchV2Response> {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value !== undefined && value !== null && value !== "") {
      params.set(key, Array.isArray(value) ? value.join(",") : String(value));
    }
  }
  // Short TTL: results stay fresh but identical queries within a browsing
  // session (esp. paging back/forth and re-entering the Browse tab) are instant.
  return cachedGet(`search:${params}`, 60_000, () => publicGet(`/api/jobs/search?${params}`));
}

// ── Alerts ───────────────────────────────────────────────────────────────────

export function createSubscription(token: string, payload: SubscriptionCreate): Promise<Subscription> {
  return call("/api/subscriptions", { method: "POST", token, json: payload });
}

export function listSubscriptions(token: string): Promise<Subscription[]> {
  return call("/api/subscriptions", { token });
}

export function deleteSubscription(token: string, id: string): Promise<Subscription> {
  return call(`/api/subscriptions/${id}`, { method: "DELETE", token });
}
