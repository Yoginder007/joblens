"use client";

import { useRef, type ReactNode, type Ref } from "react";
import { useAddress } from "@/lib/address";
import { pillsOf } from "@/lib/filters";
import { initials } from "@/lib/ui";
import type { MatchFlow } from "@/lib/useMatchFlow";
import { LABEL } from "./Choices";
import FilterPills from "./FilterPills";
import { MoreFilters, SearchFields, useNumbers } from "./Filters";
import Icon from "./Icon";
import ModeChoice from "./ModeChoice";
import ResumeUploader from "./ResumeUploader";
import { Button } from "./ui/button";

const STEPS = [
  { label: "Profile", hint: "You and your résumé" },
  { label: "Preferences", hint: "What you're looking for" },
  { label: "Review", hint: "One last look" },
];

/** The form of the match page, in three steps. */
export default function MatchWizard({ match }: { match: MatchFlow }) {
  const { account, email, fullName, file, resume } = match;
  const box = useRef<HTMLDivElement>(null);
  const rail = useRef<HTMLOListElement>(null);
  const resumeName = file?.name ?? resume?.file_name;
  const missing = !account && !fullName.trim() ? "Add your name to continue."
    : !account && !/^\S+@\S+\.\S+$/.test(email.trim()) ? "Add a valid email address to continue."
    : !resumeName ? "Upload your résumé (PDF) to continue."
    : null;
  const step = missing ? 0 : match.step;

  const go = (to: number) => {
    match.setStep(to);
    // The pressed button is gone with its step: go on with the new one.
    requestAnimationFrame(() => {
      box.current?.focus({ preventScroll: true });
      rail.current?.scrollIntoView({ block: "nearest" }); // it stands right above
    });
  };

  return (
    <div className="rounded-xl border border-border bg-card p-5 shadow-sm sm:p-8">
      {resume?.status === "ready" && (
        <Button variant="link" className="-mt-2 mb-4 px-0" onClick={match.showMatches}>
          <Icon name="left" /> Back to my matches
        </Button>
      )}
      <Rail ref={rail} current={step} last={missing ? 0 : 2} onGo={go} />
      <div key={step} ref={box} tabIndex={-1} aria-label={`Step ${step + 1} of 3: ${STEPS[step].label}`} role="group"
        className="outline-none motion-safe:animate-enter">
        {step === 0 && (
          <>
            {account ? <SignedInAs name={account.fullName} email={account.email} /> : <GuestFields match={match} />}
            <p className={`${LABEL} mb-2`}>Résumé</p>
            <ResumeUploader file={file} saved={resume} onChange={match.setFile} />
            <Buttons>
              <p className="text-xs text-muted-foreground">{missing}</p>
              <Button size="lg" disabled={!!missing} onClick={() => go(1)}>Set preferences <Icon name="right" /></Button>
            </Buttons>
          </>
        )}
        {step === 1 && (
          <>
            <Preferences />
            <Buttons>
              <Button size="lg" variant="outline" onClick={() => go(0)}><Icon name="left" /> Back</Button>
              <Button size="lg" onClick={() => go(2)}>Review <Icon name="right" /></Button>
            </Buttons>
          </>
        )}
        {step === 2 && (
          <>
            <dl className="space-y-4">
              <Row label="Candidate">{account ? account.fullName || account.email : `${fullName} · ${email}`}</Row>
              <Row label="Résumé">{resumeName}</Row>
              <Row label="Filters"><ChosenFilters /></Row>
            </dl>
            <Buttons>
              <Button size="lg" variant="outline" onClick={() => go(1)}><Icon name="left" /> Back</Button>
              <Button size="lg" className="flex-1 font-semibold" onClick={match.run}>Find matching jobs</Button>
            </Buttons>
          </>
        )}
      </div>
    </div>
  );
}

interface RailProps {
  ref: Ref<HTMLOListElement>;
  current: number;
  last: number;
  onGo: (step: number) => void;
}

function Rail({ ref, current, last, onGo }: RailProps) {
  return (
    <ol ref={ref} className="mb-8 flex scroll-mt-32 items-start justify-between gap-2">
      {STEPS.map(({ label, hint }, i) => (
        <li key={label} className="relative flex-1">
          {i > 0 && (
            <span aria-hidden className={`absolute right-1/2 top-4 -z-0 mr-6 h-px w-[calc(100%-3rem)] transition-colors ${
              i <= current ? "bg-primary" : "bg-border"}`} />
          )}
          <button type="button" disabled={i > last} aria-current={i === current ? "step" : undefined} onClick={() => onGo(i)}
            className="group relative mx-auto flex flex-col items-center gap-1.5 rounded-lg px-2 pb-1 text-center outline-none focus-visible:ring-3 focus-visible:ring-ring/50 disabled:cursor-not-allowed">
            <span className={`flex size-8 items-center justify-center rounded-lg border text-xs font-bold transition-colors ${
              i <= current ? "border-primary bg-primary text-primary-foreground" : "border-border bg-muted text-muted-foreground"}`}>
              {i < current ? <Icon name="check" bold /> : i + 1}
            </span>
            <span className={`text-xs font-bold ${i === current ? "text-foreground" : "text-muted-foreground"}`}>{label}</span>
            <span className="hidden text-[11px] text-muted-foreground sm:block">{hint}</span>
          </button>
        </li>
      ))}
    </ol>
  );
}

function SignedInAs({ name, email }: { name: string; email: string }) {
  return (
    <div className="mb-6 flex items-center gap-3 rounded-xl border border-border bg-muted/50 px-4 py-3">
      <span aria-hidden className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-foreground text-[11px] font-bold text-background">
        {initials(name || email)}
      </span>
      <p className="min-w-0 text-xs text-muted-foreground">
        <span className="block truncate text-sm font-semibold text-foreground">{name || "Signed in"}</span>
        <span className="block truncate">{email}</span>
      </p>
      <span className="ml-auto shrink-0 rounded-md bg-secondary px-2 py-1 text-[11px] font-bold text-secondary-foreground">Signed in</span>
    </div>
  );
}

function GuestFields({ match }: { match: MatchFlow }) {
  return (
    <div className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-2">
      <label>
        <span className={`${LABEL} mb-2`}>Full name</span>
        <input type="text" value={match.fullName} onChange={(event) => match.setFullName(event.target.value)}
          name="name" autoComplete="name" maxLength={255} placeholder="Your full name" className="field h-10" />
      </label>
      <label>
        <span className={`${LABEL} mb-2`}>Email</span>
        <input type="email" value={match.email} onChange={(event) => match.setEmail(event.target.value)}
          name="email" autoComplete="email" maxLength={255} placeholder="you@example.com" className="field h-10" />
      </label>
      {match.knownGuest && (
        <p className="text-xs text-muted-foreground sm:col-span-2">
          Remembered from your last visit.{" "}
          <button type="button" onClick={match.forget} className="py-1 font-semibold text-foreground hover:underline">
            Not you? Start fresh
          </button>
          {" · "}
          <button type="button" onClick={() => match.openDialog("delete")} className="py-1 font-semibold text-foreground hover:underline">
            Delete my data
          </button>
        </p>
      )}
    </div>
  );
}

function Preferences() {
  const { data } = useNumbers(true);
  return (
    <div className="space-y-6">
      <SearchFields />
      <MoreFilters counts={data?.facets} />
      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-5">
        <ModeChoice />
        <p role="status" className="text-sm text-muted-foreground">
          {data && <><b className="font-semibold text-foreground">{data.total}</b> open jobs to compare with</>}
        </p>
      </div>
    </div>
  );
}

function ChosenFilters() {
  const { filters } = useAddress();
  return pillsOf(filters).length ? <FilterPills filters={filters} /> : "None, so we look at every open job.";
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5 rounded-lg border border-border bg-muted/30 px-4 py-3 sm:flex-row sm:items-center sm:gap-4">
      <dt className={`${LABEL} w-24 shrink-0`}>{label}</dt>
      <dd className="min-w-0 flex-1 break-words text-sm font-medium text-foreground">{children}</dd>
    </div>
  );
}

function Buttons({ children }: { children: ReactNode }) {
  return <div className="mt-8 flex items-center justify-between gap-4">{children}</div>;
}
