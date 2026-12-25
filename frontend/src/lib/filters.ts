/* What jobs can be narrowed down by. "Browse" and "Match" share it, so none of them
 * can forget a filter or call it by another name.
 *
 * The names are those of the API, and they also stand in the web address:
 * ?q=python&location=Pune&location=Remote
 *
 * A filter that isn't set is missing, null (that is how the server says it) or empty. */

export interface JobFilters {
  q?: string;
  /** Any one of these has to fit; the same goes for the other lists. */
  location?: string[];
  roles?: string[];
  companies?: string[];
  sources?: string[];
  work_model?: string;
  job_type?: string;
  /** Years. A maximum of 0 is a real limit ("Fresher"). */
  experience_min?: number;
  experience_max?: number;
  /** Also jobs that don't say how many years they ask for. */
  experience_unknown?: boolean;
  posted_within_days?: number;
}

export interface Choice {
  value: string;
  label: string;
}

export const WORK_MODELS: Choice[] = [
  { value: "remote", label: "Remote" },
  { value: "hybrid", label: "Hybrid" },
  { value: "on-site", label: "On-site" },
];

export const JOB_TYPES: Choice[] = [
  { value: "full-time", label: "Full-time" },
  { value: "part-time", label: "Part-time" },
  { value: "contract", label: "Contract" },
  { value: "internship", label: "Internship" },
];

/** The values are days. */
export const POSTED_WITHIN: Choice[] = [
  { value: "1", label: "Last 24 hours" },
  { value: "3", label: "Last 3 days" },
  { value: "7", label: "Last week" },
  { value: "14", label: "Last 2 weeks" },
  { value: "30", label: "Last 30 days" },
  { value: "90", label: "Last 3 months" },
];

export interface Level extends Choice {
  min: number;
  max?: number;
}

export const EXPERIENCE: Level[] = [
  { value: "0", label: "Fresher", min: 0, max: 0 },
  { value: "0-1", label: "0–1 year", min: 0, max: 1 },
  { value: "1-3", label: "1–3 years", min: 1, max: 3 },
  { value: "3-5", label: "3–5 years", min: 3, max: 5 },
  { value: "5-8", label: "5–8 years", min: 5, max: 8 },
  { value: "8+", label: "8+ years", min: 8 },
];

export function levelOf(filters: JobFilters): Level | undefined {
  if (!asksForYears(filters)) return undefined;
  return EXPERIENCE.find((l) => l.min === (filters.experience_min ?? 0) && l.max === (filters.experience_max ?? undefined));
}

export function asksForYears(filters: JobFilters): boolean {
  return !!filters.experience_min || filters.experience_max != null;
}

// ── In the address ───────────────────────────────────────────────────────────

const LISTS = ["location", "roles", "companies", "sources"] as const;
const TEXTS = ["q", "work_model", "job_type"] as const;
const NUMBERS = { experience_min: 50, experience_max: 50, posted_within_days: 365 } as const; // up to
const numberNames = Object.keys(NUMBERS) as (keyof typeof NUMBERS)[];

/** The filters that are set, always in the same order: equal filters, equal text. */
export function toParams(filters: JobFilters): URLSearchParams {
  const params = new URLSearchParams();
  for (const name of TEXTS) if (filters[name]) params.set(name, filters[name]);
  for (const name of LISTS) for (const value of filters[name] ?? []) params.append(name, value);
  for (const name of numberNames) if (filters[name] != null) params.set(name, String(filters[name]));
  if (filters.experience_unknown && asksForYears(filters)) params.set("experience_unknown", "true");
  return params;
}

export const PAGE_SIZE = 10;

/** What "Browse" asks the server for: one page of the list. */
export function pageQuery(filters: JobFilters, sort: string, page: number): string {
  const params = toParams(filters);
  params.set("sort_by", filters.q ? sort : "date");
  params.set("limit", String(PAGE_SIZE));
  params.set("offset", String((page - 1) * PAGE_SIZE));
  params.set("include_facets", "false");
  return params.toString();
}

/** Whatever can't be a filter is left out. Links get cut off, or edited by hand. */
export function fromParams(params: URLSearchParams): JobFilters {
  const filters: JobFilters = {};
  for (const name of TEXTS) {
    const text = clean(params.get(name));
    if (text) filters[name] = text;
  }
  for (const name of LISTS) {
    const values = [...new Set(params.getAll(name).map(clean))].filter(Boolean).slice(0, 50);
    if (values.length) filters[name] = values;
  }
  for (const name of numberNames) {
    const text = params.get(name) ?? "";
    if (/^\d{1,3}$/.test(text) && Number(text) <= NUMBERS[name]) filters[name] = Number(text);
  }
  if (!filters.posted_within_days) delete filters.posted_within_days;
  if (params.get("experience_unknown") === "true") filters.experience_unknown = true;
  return filters;
}

function clean(text: string | null): string {
  return (text ?? "").replaceAll("\0", "").trim().slice(0, 200);
}

// ── In words ─────────────────────────────────────────────────────────────────

export interface Pill {
  key: string;
  label: string;
  /** What changes when it is taken away. */
  without: Partial<JobFilters>;
}

/** One pill per filter that is set. */
export function pillsOf(filters: JobFilters): Pill[] {
  const pills: Pill[] = [];
  if (filters.q) pills.push({ key: "q", label: `“${filters.q}”`, without: { q: undefined } });
  for (const name of LISTS) {
    const values = filters[name] ?? [];
    if (name === "sources" && values.length > 3) {
      pills.push({ key: name, label: `${values.length} career portals`, without: { sources: undefined } });
      continue;
    }
    for (const value of values) {
      const label = name === "sources" ? `from ${value}` : value;
      pills.push({ key: `${name}:${value}`, label, without: { [name]: values.filter((other) => other !== value) } });
    }
  }
  if (asksForYears(filters)) {
    pills.push({
      key: "experience",
      label: yearsInWords(filters) + (filters.experience_unknown ? " or not stated" : ""),
      without: { experience_min: undefined, experience_max: undefined, experience_unknown: undefined },
    });
  }
  for (const [name, choices] of [["work_model", WORK_MODELS], ["job_type", JOB_TYPES]] as const) {
    const value = filters[name];
    if (value) pills.push({ key: name, label: labelOf(choices, value), without: { [name]: undefined } });
  }
  if (filters.posted_within_days) {
    const days = String(filters.posted_within_days);
    pills.push({
      key: "posted",
      label: POSTED_WITHIN.find((c) => c.value === days)?.label ?? `Last ${days} days`,
      without: { posted_within_days: undefined },
    });
  }
  return pills;
}

export function labelOf(choices: Choice[], value: string): string {
  return choices.find((choice) => choice.value === value)?.label ?? value;
}

function yearsInWords(filters: JobFilters): string {
  const { experience_min: min = 0, experience_max: max } = filters;
  return levelOf(filters)?.label ?? (max == null ? `${min}+ years` : `${min}–${max} years`);
}

// ── Numbers of jobs ──────────────────────────────────────────────────────────

/** How many jobs ask for the years of a level, from the numbers for each year. */
export function jobsAtLevel(level: Level, jobsByYears: Record<string, number>): number {
  return Object.entries(jobsByYears)
    .filter(([years]) => Number(years) >= level.min && Number(years) <= (level.max ?? Infinity))
    .reduce((sum, [, jobs]) => sum + jobs, 0);
}
