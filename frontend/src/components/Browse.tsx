"use client";

import { useState } from "react";
import { useAddress } from "@/lib/address";
import { API_BASE } from "@/lib/config";
import { pageQuery } from "@/lib/filters";
import { useServer } from "@/lib/server";
import { refreshLabel } from "@/lib/ui";
import { useHydrated } from "@/lib/useHydrated";
import AnimatedNumber from "./AnimatedNumber";
import { FilterBar } from "./Filters";
import Hero from "./Hero";
import JobList from "./JobList";
import RotatingWord from "./RotatingWord";
import SortChoice from "./SortChoice";
import WhenAwake from "./WhenAwake";

/** All open jobs. */
export default function Browse() {
  const { filters, sort } = useAddress();
  return (
    <WhenAwake>
      <EarlyList />
      <Hero title={<>Discover <RotatingWord words={["every open role.", "your next role.", "the perfect fit."]} /></>}
        subtitle="Browse every open job across all our sources. No résumé needed.">
        <LiveRoles />
      </Hero>
      <FilterBar withNumbers>{filters.q && <SortChoice sort={sort} />}</FilterBar>
      <JobList />
    </WhenAwake>
  );
}

/** The list as nearly everybody sees it first. Named in the prepared page, so the browser
 * asks for it at once, instead of waiting for our scripts. */
function EarlyList() {
  const [prepared] = useState(!useHydrated());
  return prepared && (
    <link rel="preload" as="fetch" crossOrigin="anonymous" href={`${API_BASE}/api/jobs/search?${pageQuery({}, "date", 1)}`} />
  );
}

function LiveRoles() {
  const { health } = useServer();
  const refreshed = health?.last_refreshed_at ? refreshLabel(health.last_refreshed_at) : null;
  return (
    // As high as its content, so the page doesn't jump when the numbers come in.
    <div className="mt-6 flex min-h-9 flex-wrap items-center justify-center gap-3 text-sm">
      {!!health?.active_jobs && (
        <span className="inline-flex items-center gap-2 rounded-full border border-border bg-background px-3 py-1.5 font-medium motion-safe:animate-enter">
          <span aria-hidden className="relative flex size-2">
            <span className="absolute inline-flex size-full rounded-full bg-green-500 opacity-60 motion-safe:animate-ping" />
            <span className="relative inline-flex size-2 rounded-full bg-green-500" />
          </span>
          <AnimatedNumber value={health.active_jobs} />
          <span className="font-normal text-muted-foreground">open roles</span>
        </span>
      )}
      {refreshed && (
        <span className={refreshed.stale ? "text-amber-700 dark:text-amber-400" : "text-muted-foreground"}>{refreshed.text}</span>
      )}
    </div>
  );
}
