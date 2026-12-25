"use client";

import { useEffect, useRef, useState, type CSSProperties, type KeyboardEvent } from "react";
import { changeAddress, clearFilters, closeJob, useAddress } from "@/lib/address";
import { searchJobs, type JobSummary } from "@/lib/api";
import { toParams } from "@/lib/filters";
import { dateLabel } from "@/lib/ui";
import { useAnswer } from "@/lib/useAnswer";
import { useHydrated } from "@/lib/useHydrated";
import { useMediaQuery } from "@/lib/useMediaQuery";
import ApplyLink from "./ApplyLink";
import CompanyAvatar from "./CompanyAvatar";
import Icon, { Spinner } from "./Icon";
import JobDetails from "./JobDetails";
import JobDrawer from "./JobDrawer";
import JobFacts from "./JobFacts";
import Problem from "./Problem";
import Skills from "./Skills";
import { Button } from "./ui/button";

const PAGE_SIZE = 10;

/** The jobs for the filters in the address, page by page. On a wide screen the details
 * stand beside the list, elsewhere they slide in over it. */
export default function JobList() {
  const { filters, sort, page, job: opened } = useAddress();
  const ready = useHydrated();
  const wide = useMediaQuery("(min-width: 1280px)");
  const top = useRef<HTMLDivElement>(null);
  const [turn, setTurn] = useState(1); // 1: the pages turn forward, -1: back

  const queryFor = (page: number) => {
    const params = toParams(filters);
    params.set("sort_by", filters.q ? sort : "date");
    params.set("limit", String(PAGE_SIZE));
    params.set("offset", String((page - 1) * PAGE_SIZE));
    params.set("include_facets", "false");
    return params.toString();
  };
  const { data, error, loading, slow, retry } = useAnswer(ready ? queryFor(page) : null, searchJobs);
  const jobs = data?.jobs ?? [];
  const total = data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  // Have the next page ready before somebody asks for it.
  const next = data && !loading && page < pages ? queryFor(page + 1) : null;
  useEffect(() => {
    if (next) searchJobs(next).catch(() => {});
  }, [next]);

  const open = (id: string) => changeAddress({ job: id }, wide ? "replace" : "push");
  const go = (to: number) => {
    setTurn(to > page ? 1 : -1);
    changeAddress({ page: to, job: undefined });
    top.current?.scrollIntoView({ block: "nearest" });
  };

  // Up and down go through the list, but only from inside of it: elsewhere they scroll.
  const onKeyDown = (event: KeyboardEvent<HTMLUListElement>) => {
    const step = event.key === "ArrowDown" ? 1 : event.key === "ArrowUp" ? -1 : 0;
    const titles = [...event.currentTarget.querySelectorAll<HTMLButtonElement>("h3 button")];
    const at = titles.indexOf(event.target as HTMLButtonElement);
    if (!wide || !step || at < 0) return;
    event.preventDefault();
    titles[at + step]?.focus();
    titles[at + step]?.click();
  };

  if (error) return <Problem message={error.message} onRetry={retry} />;
  if (!data) return <Skeleton slow={slow} />;
  if (!jobs.length && !loading) {
    return total > 0 ? (
      <Nothing title="This page is empty by now" hint="Some jobs have been closed." button="To the first page" onPress={() => go(1)} />
    ) : (
      <Nothing title="No jobs match your filters" hint="Take a filter away, or try another keyword." button="Clear all filters" onPress={clearFilters} />
    );
  }

  const shown = opened ?? (wide ? jobs[0]?.id : undefined);
  const known = jobs.find((job) => job.id === shown);
  const pager = (place: string) => <Pager label={place} page={page} pages={pages} loading={loading} onGo={go} />;

  return (
    <div>
      <div ref={top} className="mb-4 flex scroll-mt-32 items-center justify-between gap-4">
        <p role="status" className="text-sm text-muted-foreground">
          {slow ? "The server is slow. Still trying…" : (
            <>Showing <b className="font-semibold text-foreground">{(page - 1) * PAGE_SIZE + 1}–{Math.min(page * PAGE_SIZE, total)}</b> of{" "}
              <b className="font-semibold text-foreground">{total}</b> jobs</>
          )}
        </p>
        {pager("Pages")}
      </div>

      <div className="xl:grid xl:grid-cols-[420px_minmax(0,1fr)] xl:items-start xl:gap-6">
        <div>
          <ul key={jobs[0]?.id} onKeyDown={onKeyDown} aria-busy={loading} style={{ "--turn": `${turn * 24}px` } as CSSProperties}
            className={`grid grid-cols-1 gap-x-5 transition-opacity duration-200 motion-safe:animate-turn md:grid-cols-2 xl:grid-cols-1 ${loading ? "opacity-60" : ""}`}>
            {jobs.map((job) => <JobItem key={job.id} job={job} open={wide && job.id === shown} onOpen={open} />)}
          </ul>
          <div className="mt-8 flex justify-center">{pager("Pages, below the list")}</div>
        </div>

        {/* A new one for each job, so it starts at its top. */}
        <section key={shown} aria-label="Job details"
          className="sticky top-24 hidden max-h-[calc(100vh-7.5rem)] overflow-y-auto rounded-xl border border-border bg-card shadow-sm xl:block">
          {wide && shown && <JobDetails id={shown} known={known} />}
        </section>
      </div>

      <JobDrawer id={wide ? undefined : opened} known={known} onClose={closeJob} />
    </div>
  );
}

function JobItem({ job, open, onOpen }: { job: JobSummary; open: boolean; onOpen: (id: string) => void }) {
  return (
    <li className={`relative flex flex-col gap-3 border-b border-border p-5 transition-colors hover:bg-muted/50 xl:last:border-0 ${
      open ? "bg-muted shadow-[inset_4px_0_0_var(--primary)]" : ""}`}>
      <div className="flex items-start gap-3">
        <CompanyAvatar name={job.company} />
        <div className="min-w-0 flex-1">
          <h3 className="text-sm font-semibold leading-snug text-foreground">
            {/* The button covers the whole card; the link below lies on top of it. */}
            <button type="button" aria-current={open || undefined} onClick={() => onOpen(job.id)}
              className="text-left outline-none after:absolute after:inset-0 focus-visible:after:ring-3 focus-visible:after:ring-inset focus-visible:after:ring-ring/50">
              {job.title}
            </button>
          </h3>
          <p className="mt-0.5 text-xs text-muted-foreground">
            <span className="font-medium text-foreground">{job.company}</span>
            {job.source !== job.company && ` · via ${job.source}`}
            {job.role_category && ` · ${job.role_category}`}
          </p>
        </div>
      </div>
      <p className="line-clamp-2 text-xs text-muted-foreground xl:hidden">{job.summary}</p>
      <JobFacts job={job} />
      <Skills names={job.technical_skills} most={5} />
      <div className="mt-auto flex items-center justify-between gap-3">
        <p className="text-xs text-muted-foreground">{dateLabel(job)}</p>
        <ApplyLink job={job} className="relative" />
      </div>
    </li>
  );
}

interface PagerProps {
  label: string;
  page: number;
  pages: number;
  loading: boolean;
  onGo: (page: number) => void;
}

function Pager({ label, page, pages, loading, onGo }: PagerProps) {
  return (
    <nav aria-label={label} className="flex items-center gap-2">
      <Button variant="outline" size="icon-lg" disabled={page <= 1} onClick={() => onGo(page - 1)} aria-label="Previous page">
        <Icon name="left" />
      </Button>
      <span className="relative min-w-14 text-center font-mono text-xs text-muted-foreground">
        <span className="sr-only">Page </span>{page} / {pages}
        {loading && <Spinner className="absolute -bottom-3.5 left-1/2 size-3 -translate-x-1/2" />}
      </span>
      <Button variant="outline" size="icon-lg" disabled={page >= pages} onClick={() => onGo(page + 1)} aria-label="Next page">
        <Icon name="right" />
      </Button>
    </nav>
  );
}

function Skeleton({ slow }: { slow: boolean }) {
  return (
    <div>
      <p role="status" className="mb-4 text-sm text-muted-foreground">
        {slow ? "The server is slow. Still trying…" : "Loading jobs…"}
      </p>
      <div aria-hidden className="grid grid-cols-1 gap-5 md:grid-cols-2">
        {Array.from({ length: 6 }, (_, i) => <div key={i} className="h-44 rounded-xl bg-muted motion-safe:animate-pulse" />)}
      </div>
    </div>
  );
}

interface NothingProps {
  title: string;
  hint: string;
  button: string;
  onPress: () => void;
}

/** An empty list, with a way out. */
export function Nothing({ title, hint, button, onPress }: NothingProps) {
  return (
    <div className="py-16 text-center">
      <span className="mx-auto mb-4 flex size-16 items-center justify-center rounded-2xl bg-muted text-muted-foreground">
        <Icon name="search" className="size-7" />
      </span>
      <p role="status" className="font-semibold text-foreground">{title}</p>
      <p className="mb-5 mt-1 text-sm text-muted-foreground">{hint}</p>
      <Button variant="outline" size="lg" onClick={onPress}>{button}</Button>
    </div>
  );
}
