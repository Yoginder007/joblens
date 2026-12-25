/* Small texts shared by lists, cards and details. */
import type { JobSummary } from "./api";

/** One or two letters for a picture that isn't there: "Goldman Sachs" → "GS". */
export function initials(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean);
  const letters = words.length > 1 ? words[0][0] + words[1][0] : (words[0] ?? "?").slice(0, 2);
  return letters.toUpperCase();
}

/* The companies whose job boards we read. All others show their initials: an address
 * made up from the name often brings somebody else's logo. */
const WEBSITES: Record<string, string> = {
  Airbnb: "airbnb.com", Amazon: "amazon.com", Cloudflare: "cloudflare.com", Coinbase: "coinbase.com", CRED: "cred.club",
  Databricks: "databricks.com", Datadog: "datadoghq.com", Elastic: "elastic.co", "Fi (epiFi)": "fi.money",
  GitLab: "gitlab.com", Groww: "groww.in", HackerRank: "hackerrank.com", "Hevo Data": "hevodata.com",
  InMobi: "inmobi.com", Meesho: "meesho.com", MongoDB: "mongodb.com", Okta: "okta.com", Paytm: "paytm.com",
  Razorpay: "razorpay.com", Stripe: "stripe.com", Twilio: "twilio.com",
};

export function companyLogo(name: string): string | null {
  const website = WEBSITES[name];
  return website ? `https://www.google.com/s2/favicons?domain=${website}&sz=64` : null;
}

/** The real posting date, or when we first listed the job. */
export function dateLabel(job: Pick<JobSummary, "posted_date" | "scraped_at">): string {
  return job.posted_date ? `Posted ${daysAgo(job.posted_date)}` : `Added ${daysAgo(job.scraped_at)}`;
}

export function yearsLabel(years: number): string {
  return years === 0 ? "Freshers welcome" : `${years}+ years`;
}

/** "₹12,00,000 – ₹18,00,000". Sources don't tell whether that is for a year or a month. */
export function payLabel(job: Pick<JobSummary, "salary_min" | "salary_max" | "salary_currency">): string | null {
  const { salary_currency: currency, salary_min: min, salary_max: max } = job;
  if (!currency || !(min || max)) return null;
  const format = (amount: string) =>
    new Intl.NumberFormat("en-IN", { style: "currency", currency, maximumFractionDigits: 0 }).format(Number(amount));
  if (!max) return `From ${format(min!)}`;
  if (!min) return `Up to ${format(max)}`;
  return Number(min) === Number(max) ? format(min) : `${format(min)} – ${format(max)}`;
}

/** "Updated today", or a warning once the daily refresh has missed two days. */
export function refreshLabel(at: string): { text: string; stale: boolean } {
  const stale = Date.now() - new Date(at).getTime() > 2 * DAY_MS;
  return { stale, text: stale ? `Last updated ${daysAgo(at)}, some jobs may be closed` : `Updated ${daysAgo(at)}` };
}

const DAY_MS = 86_400_000;
const midnight = (date: Date) => new Date(date).setHours(0, 0, 0, 0);

/** By the calendar, as people count: in the morning, a job from last evening is from yesterday. */
export function daysAgo(at: string): string {
  const days = Math.round((midnight(new Date()) - midnight(new Date(at))) / DAY_MS);
  if (days <= 0) return "today";
  if (days === 1) return "yesterday";
  if (days < 30) return `${days} days ago`;
  const months = Math.floor(days / 30);
  return months === 1 ? "a month ago" : `${months} months ago`;
}
