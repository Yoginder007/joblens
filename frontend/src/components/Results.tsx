"use client";

import { useState, type FormEvent, type ReactNode } from "react";
import { changeAddress, clearFilters, closeJob, useAddress } from "@/lib/address";
import type { Match } from "@/lib/api";
import { pillsOf } from "@/lib/filters";
import { MOST, type MatchFlow } from "@/lib/useMatchFlow";
import { useServer } from "@/lib/server";
import AnimatedNumber from "./AnimatedNumber";
import { LABEL } from "./Choices";
import { FilterBar } from "./Filters";
import { Spinner } from "./Icon";
import JobAlerts from "./JobAlerts";
import JobDrawer from "./JobDrawer";
import { Nothing } from "./JobList";
import MatchCard, { WhyItFits } from "./MatchCard";
import ModeChoice from "./ModeChoice";
import Problem from "./Problem";
import Skills from "./Skills";
import { Button } from "./ui/button";

/** The jobs that fit the résumé, best first. */
export default function Results({ match }: { match: MatchFlow }) {
  const { filters, job: opened } = useAddress();
  const { health } = useServer();
  const { login, resume, matches, loading, slow, problem } = match;
  const profile = resume?.parsed_data;
  const jobs = matches?.eligible_jobs ?? [];
  const total = matches?.total_eligible ?? 0;
  const known = jobs.find((job) => job.id === opened);

  return (
    <div className="motion-safe:animate-enter">
      <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-3xl font-semibold tracking-tight text-foreground">Your matches</h1>
          <p className="mt-1 truncate text-sm text-muted-foreground">
            {profile?.current_title ? `${profile.current_title} · ` : ""}{resume?.file_name}
          </p>
        </div>
        <Button variant="outline" size="lg" onClick={() => match.back()}>Change résumé</Button>
      </div>

      {profile?.parser === "regex" && (
        <p className="mb-6 rounded-lg border border-border bg-muted/50 px-4 py-3 text-sm text-muted-foreground">
          We could only read your résumé in a simple way, so some skills may be missing. Uploading it again later may bring better matches.
        </p>
      )}

      <div className="mb-8 grid grid-cols-1 gap-4 sm:grid-cols-3">
        <Card label="Matches">
          <p className="text-3xl font-bold text-foreground">{matches ? <AnimatedNumber value={total} /> : "…"}</p>
          <p className="mt-1 text-xs text-muted-foreground">
            {jobs.length > 0 ? `The best one fits ${Math.round(jobs[0].match_score)}%` : "Open jobs that fit you"}
          </p>
        </Card>
        <Card label="Your experience"><Experience key={resume?.id} years={profile?.total_years_experience ?? null} onSave={match.setYears} /></Card>
        <Card label="Often asked for, not in your résumé"><MissingSkills jobs={jobs} /></Card>
      </div>

      <FilterBar><ModeChoice /></FilterBar>
      {health?.email_alerts && login && resume && <JobAlerts login={login} resumeId={resume.id} />}

      {problem ? <Problem message={problem.message} onRetry={match.retry} />
        : !matches ? (
          <p role="status" className="flex items-center justify-center gap-3 py-24 text-sm text-muted-foreground">
            <Spinner /> {slow ? "The server is slow. Still trying…" : "Comparing your résumé with every open job…"}
          </p>
        ) : !jobs.length && !loading ? (
          pillsOf(filters).length ? (
            <Nothing title="No matches with these filters" hint="Take a filter away to see more jobs." button="Clear all filters" onPress={clearFilters} />
          ) : (
            <Nothing title="No open job fits yet" hint="New jobs come in every day. You can also check what we read from your résumé."
              button="Change résumé" onPress={() => match.back()} />
          )
        ) : (
          <>
            <p role="status" className="mb-4 flex items-center gap-2 text-sm text-muted-foreground">
              {slow ? "The server is slow. Still trying…" : total > jobs.length ? `The best ${jobs.length} of ${total}` : `${total} ${total === 1 ? "job" : "jobs"}, best first`}
              {loading && <Spinner className="size-3.5" />}
            </p>
            <ol aria-busy={loading} className={`grid grid-cols-1 gap-5 transition-opacity duration-200 md:grid-cols-2 xl:grid-cols-3 ${loading ? "opacity-60" : ""}`}>
              {jobs.map((job, i) => (
                <MatchCard key={job.id} match={job} rank={i + 1} onOpen={() => changeAddress({ job: job.id })} />
              ))}
            </ol>
            {total > jobs.length && (
              <div className="mt-8 text-center">
                {match.limit < MOST ? (
                  <Button variant="outline" size="lg" disabled={loading} onClick={match.showMore}>Show more</Button>
                ) : (
                  <p className="text-sm text-muted-foreground">These are your best {MOST} matches. Use the filters to see others.</p>
                )}
              </div>
            )}
          </>
        )}

      <p className="mt-16 text-center text-xs text-muted-foreground">
        We keep what we read from your résumé, not the file, so that your matches are here when you come back.{" "}
        {!match.account && <>After 30 days we delete it{health?.email_alerts && ", unless you have a job alert"}.{" "}</>}
        <button type="button" onClick={() => match.openDialog("delete")} className="py-1 underline underline-offset-2 hover:text-foreground">
          {match.account ? "Delete my account" : "Delete my data"}
        </button>
      </p>

      <JobDrawer id={opened} known={known} onClose={closeJob}>{known && <WhyItFits match={known} />}</JobDrawer>
    </div>
  );
}

function Card({ label, children }: { label: string; children: ReactNode }) {
  return (
    <section aria-label={label} className="panel p-5">
      <p aria-hidden className={`${LABEL} mb-1.5`}>{label}</p>
      {children}
    </section>
  );
}

/** The years we read from the résumé. They decide which jobs are shown, so the person can correct them. */
function Experience({ years, onSave }: { years: number | null; onSave: (years: number | null) => Promise<void> }) {
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const save = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const text = String(new FormData(event.currentTarget).get("years") ?? "").trim();
    setBusy(true);
    setError(null);
    try {
      await onSave(text ? Number(text) : null);
      setEditing(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    }
    setBusy(false);
  };

  if (!editing) {
    return (
      <>
        <p className="text-3xl font-bold text-foreground">
          {years === null ? "Not known" : <>{years}<span className="text-base font-medium text-muted-foreground"> {years === 1 ? "year" : "years"}</span></>}
        </p>
        <button type="button" onClick={() => setEditing(true)}
          className="mt-0.5 py-1 text-xs text-muted-foreground underline underline-offset-2 hover:text-foreground">
          {years === null ? "Say it, so only fitting jobs are shown" : "Not right? Change it"}
        </button>
      </>
    );
  }
  return (
    <form onSubmit={save}>
      <div className="flex items-center gap-2">
        <input type="number" name="years" defaultValue={years ?? ""} min={0} max={40} step="any" autoFocus
          aria-label="Years of experience" aria-describedby="years-help" className="field h-9 w-20" />
        <Button type="submit" size="lg" disabled={busy}>{busy ? "Saving…" : "Save"}</Button>
        <Button type="button" size="lg" variant="ghost" onClick={() => setEditing(false)}>Cancel</Button>
      </div>
      <p id="years-help" className="mt-1.5 text-xs text-muted-foreground">Empty means you&apos;d rather not say.</p>
      {error && <p role="alert" className="mt-1 text-xs text-destructive">{error}</p>}
    </form>
  );
}

function MissingSkills({ jobs }: { jobs: Match[] }) {
  const counts = new Map<string, number>();
  for (const { matched_skills } of jobs) {
    for (const { skill, found_in_resume } of matched_skills) {
      if (!found_in_resume) counts.set(skill, (counts.get(skill) ?? 0) + 1);
    }
  }
  const names = [...counts].sort((a, b) => b[1] - a[1]).slice(0, 5).map(([skill]) => skill);
  return names.length ? <div className="mt-2"><Skills names={names} /></div>
    : <p className="mt-2 text-sm text-muted-foreground">Nothing stands out.</p>;
}
