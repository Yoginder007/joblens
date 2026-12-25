"use client";

import { useRef, useState, type ReactNode } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { changeFilters, useAddress } from "@/lib/address";
import { getPortals, getSearchOptions, searchJobs, type Counts, type Portal } from "@/lib/api";
import {
  EXPERIENCE, JOB_TYPES, POSTED_WITHIN, WORK_MODELS, asksForYears, jobsAtLevel, levelOf, pillsOf, toParams, type Choice,
} from "@/lib/filters";
import { EASE } from "@/lib/motion";
import { useAnswer } from "@/lib/useAnswer";
import Choices from "./Choices";
import FilterPills from "./FilterPills";
import Icon from "./Icon";
import KeywordField from "./KeywordField";
import PickMany from "./PickMany";
import Problem from "./Problem";
import { Button } from "./ui/button";

interface FilterBarProps {
  /** Say how many open jobs each choice has. */
  withNumbers?: boolean;
  /** More controls, at the right. */
  children?: ReactNode;
}

/** Search and filters for a list. The rarer filters stay folded in until somebody wants them. */
export function FilterBar({ withNumbers = false, children }: FilterBarProps) {
  const { filters } = useAddress();
  const [open, setOpen] = useState(false);
  const { data } = useNumbers(withNumbers && open);
  const folded = pillsOf({ ...filters, q: undefined, location: undefined }).length;
  const box = useRef<HTMLElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);

  const showJobs = () => {
    setOpen(false);
    toggle.current?.focus({ preventScroll: true });
    box.current?.scrollIntoView();
  };

  return (
    <section ref={box} aria-label="Search and filters" className="panel mb-8 scroll-mt-32 space-y-4 p-4 sm:p-6">
      <SearchFields />
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Button ref={toggle} variant="outline" size="lg" aria-expanded={open} onClick={() => setOpen(!open)}>
          <Icon name="filter" />
          {open ? "Fewer filters" : "More filters"}
          {folded > 0 && (
            <span className="rounded-full bg-primary px-1.5 text-[11px] font-bold tabular-nums text-primary-foreground">
              {folded}<span className="sr-only"> in use</span>
            </span>
          )}
        </Button>
        {children}
      </div>
      <FilterPills filters={filters} />
      <AnimatePresence initial={false}>
        {open && (
          <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.35, ease: EASE }} className="-mx-1 overflow-hidden px-1">
            <div className="border-t border-border pb-1 pt-5">
              <MoreFilters counts={data?.facets} />
              {/* The list has followed every choice, but on a phone it is far below. */}
              <Button size="lg" className="mt-8 w-full sm:w-auto sm:px-5" onClick={showJobs}>
                {data ? `Show ${data.total} ${data.total === 1 ? "job" : "jobs"}` : "Show the jobs"}
              </Button>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </section>
  );
}

/** How many open jobs pass the filters: in total, and for each further choice. */
export function useNumbers(wanted: boolean) {
  const params = toParams(useAddress().filters);
  params.set("limit", "1");
  return useAnswer(wanted ? params.toString() : null, searchJobs);
}

/** What nearly everybody looks for: words and places. */
export function SearchFields() {
  const { filters } = useAddress();
  const { data } = useAnswer("options", getSearchOptions);
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <div>
        <KeywordField value={filters.q ?? ""} suggestions={data?.keywords ?? []} onChange={(q) => changeFilters({ q })} />
      </div>
      <div>
        <PickMany label="Places" placeholder="Bengaluru, Pune, Remote…" options={data?.places ?? []} ownWords
          nothing="Type a city" chosen={filters.location ?? []} onChange={(location) => changeFilters({ location })} />
      </div>
    </div>
  );
}

const DAYS_COUNTED: Record<string, string> = { 1: "24h", 3: "3d", 7: "7d", 14: "14d", 30: "30d", 90: "90d" };
const PORTAL_GROUPS: { group: Portal["group"]; label: string }[] = [
  { group: "india", label: "Indian companies" },
  { group: "global", label: "Global companies" },
  { group: "aggregator", label: "Job search engines" },
];

/** All other filters. */
export function MoreFilters({ counts }: { counts?: Counts | null }) {
  const { filters } = useAddress();
  const options = useAnswer("options", getSearchOptions);
  const portals = useAnswer("portals", getPortals);
  const { roles = [], sources = [] } = filters;
  const level = levelOf(filters);
  const yearsUnknown = counts?.experience.unknown;

  /** Only one of the choices, or none. Pressing it again takes it away. */
  const one = (name: "work_model" | "job_type", choices: Choice[], jobs?: Record<string, number>) => ({
    choices: choices.map((choice) => ({ ...choice, jobs: jobs && (jobs[choice.value] ?? 0) })),
    chosen: filters[name] ? [filters[name]] : [],
    onPress: (value: string) => changeFilters({ [name]: value === filters[name] ? undefined : value }),
    first: { label: "Any", on: !filters[name], onPress: () => changeFilters({ [name]: undefined }) },
  });
  const years = (min?: number, max?: number) =>
    changeFilters({ experience_min: min || undefined, experience_max: max, ...(min === undefined && { experience_unknown: undefined }) });

  return (
    <div className="space-y-6">
      {(options.error || portals.error) && (
        <Problem message="Some choices couldn't be loaded."
          onRetry={() => { if (options.error) options.retry(); if (portals.error) portals.retry(); }} />
      )}

      {!!options.data?.roles.length && (
        <Choices label="Role" note="pick all that fit" chosen={roles}
          choices={options.data.roles.map((role) => ({ value: role, label: role, jobs: counts ? counts.roles[role] ?? 0 : undefined }))}
          onPress={(role) => changeFilters({ roles: toggled(roles, role) })} />
      )}

      <Choices label="Experience" note="that the job asks for" chosen={level ? [level.value] : []}
        choices={EXPERIENCE.map((l) => ({ ...l, jobs: counts ? jobsAtLevel(l, counts.experience) : undefined }))}
        onPress={(value) => {
          const next = EXPERIENCE.find((l) => l.value === value && l !== level);
          years(next?.min, next?.max);
        }}
        first={{ label: "Any", on: !asksForYears(filters), onPress: () => years() }}>
        {asksForYears(filters) && (
          <label className="mt-2 inline-flex cursor-pointer items-center gap-2 py-1 text-xs text-muted-foreground">
            <input type="checkbox" className="size-4 accent-foreground" checked={!!filters.experience_unknown}
              onChange={(event) => changeFilters({ experience_unknown: event.target.checked || undefined })} />
            Also jobs that don&apos;t say it{yearsUnknown !== undefined && ` (${yearsUnknown})`}
          </label>
        )}
      </Choices>

      <div className="grid gap-6 lg:grid-cols-2">
        <Choices label="Work model" {...one("work_model", WORK_MODELS, counts?.work_model)} />
        <Choices label="Job type" {...one("job_type", JOB_TYPES, counts?.job_types)} />
      </div>

      <Choices label="Posted" chosen={[String(filters.posted_within_days ?? "")]}
        choices={POSTED_WITHIN.map((c) => ({ ...c, jobs: counts?.posted_within[DAYS_COUNTED[c.value]] }))}
        onPress={(days) => changeFilters({ posted_within_days: Number(days) === filters.posted_within_days ? undefined : Number(days) })}
        first={{ label: "Any time", on: !filters.posted_within_days, onPress: () => changeFilters({ posted_within_days: undefined }) }} />

      <div>
        <PickMany label="Companies" placeholder="Amazon, Paytm…" nothing="No company of this name has open jobs"
          options={options.data?.companies.map((name) => ({ name })) ?? []}
          chosen={filters.companies ?? []} onChange={(companies) => changeFilters({ companies })} />
      </div>

      {PORTAL_GROUPS.map(({ group, label }) => {
        const names = portals.data?.filter((p) => p.group === group && p.jobs > 0).map((p) => p.company) ?? [];
        if (!names.length) return null;
        const others = sources.filter((name) => !names.includes(name));
        const all = names.every((name) => sources.includes(name));
        return (
          <Choices key={group} label={`Career portals: ${label}`} note="none chosen means all" chosen={sources}
            choices={names.map((name) => ({ value: name, label: name, jobs: counts ? counts.sources[name] ?? 0 : undefined }))}
            onPress={(name) => changeFilters({ sources: toggled(sources, name) })}
            first={names.length > 1 ? {
              label: `All ${names.length}`, on: all, onPress: () => changeFilters({ sources: all ? others : [...others, ...names] }),
            } : undefined} />
        );
      })}
    </div>
  );
}

function toggled(list: string[], value: string): string[] {
  return list.includes(value) ? list.filter((other) => other !== value) : [...list, value];
}
