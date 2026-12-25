"use client";

/* The web address holds what the person has chosen. So a reload keeps it, a link
 * shares it, and the Back button undoes the last step instead of leaving the site. */

import { useMemo, useSyncExternalStore } from "react";
import { fromParams, toParams, type JobFilters } from "./filters";

export type Sort = "date" | "relevance";
/** "semantic" compares texts and skills, "direct" only skills. */
export type MatchMode = "semantic" | "direct";

export interface Address {
  filters: JobFilters;
  sort: Sort;
  /** From 1. */
  page: number;
  /** The job whose details are open. */
  job?: string;
  mode: MatchMode;
}

function read(search: string): Address {
  const params = new URLSearchParams(search);
  const job = params.get("job") ?? "";
  return {
    filters: fromParams(params),
    sort: params.get("sort") === "relevance" ? "relevance" : "date",
    page: Math.min(Math.max(parseInt(params.get("page") ?? "", 10) || 1, 1), 5000),
    job: /^[0-9a-f-]{36}$/i.test(job) ? job : undefined,
    mode: params.get("mode") === "direct" ? "direct" : "semantic",
  };
}

function write({ filters, sort, page, job, mode }: Address): string {
  const params = toParams(filters);
  if (sort !== "date") params.set("sort", sort);
  if (page > 1) params.set("page", String(page));
  if (job) params.set("job", job);
  if (mode !== "semantic") params.set("mode", mode);
  return params.size ? `?${params}` : "";
}

const listeners = new Set<() => void>();

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  window.addEventListener("popstate", listener); // Back and Forward
  return () => {
    listeners.delete(listener);
    window.removeEventListener("popstate", listener);
  };
}

export function useAddress(): Address {
  // The prepared page is the same for everybody; what the address says follows at once.
  const search = useSyncExternalStore(subscribe, () => window.location.search, () => "");
  return useMemo(() => read(search), [search]);
}

/** "push" is a step that Back undoes, "replace" isn't. */
export function changeAddress(part: Partial<Address>, how: "push" | "replace" = "push"): void {
  const search = write({ ...read(window.location.search), ...part });
  if (search === window.location.search) return;
  const url = window.location.pathname + search;
  if (how === "push") window.history.pushState({ jobOpened: !!part.job }, "", url);
  else window.history.replaceState(window.history.state, "", url);
  listeners.forEach((listener) => listener());
}

/** Other filters mean another list, so it starts again on its first page. */
export function changeFilters(part: Partial<JobFilters>): void {
  const { filters } = read(window.location.search);
  changeAddress({ filters: { ...filters, ...part }, page: 1, job: undefined });
}

export function clearFilters(): void {
  changeAddress({ filters: {}, page: 1, job: undefined });
}

/** Take the open job out of the address again. */
export function closeJob(): void {
  // Going back leaves no trace; otherwise the Back button would open the job once more.
  if (window.history.state?.jobOpened) window.history.back();
  else changeAddress({ job: undefined }, "replace");
}

/** For the way to another page: it keeps the filters. */
export function filtersInAddress(): string {
  const params = toParams(read(window.location.search).filters);
  return params.size ? `?${params}` : "";
}
