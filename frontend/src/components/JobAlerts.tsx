"use client";

import { useState, type FormEvent } from "react";
import { useAddress } from "@/lib/address";
import { createAlert, type Alert } from "@/lib/api";
import { pillsOf } from "@/lib/filters";
import type { Session } from "@/lib/session";
import AlertList, { useAlerts } from "./AlertList";
import Icon from "./Icon";
import { Button } from "./ui/button";

// Scores of 65 and more are good matches.
const MIN_SCORES = [
  { value: 0, label: "Every match" },
  { value: 50, label: "50% and better" },
  { value: 65, label: "65% and better" },
  { value: 80, label: "80% and better" },
];

/** Get new jobs like these by email. */
export default function JobAlerts({ login, resumeId }: { login: Session; resumeId: string }) {
  const { filters } = useAddress();
  const alerts = useAlerts(login.token);
  const [busy, setBusy] = useState(false);
  const [created, setCreated] = useState<Alert | null>(null);
  const [error, setError] = useState<string | null>(null);

  const create = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    setCreated(null);
    try {
      setCreated(await createAlert(login.token, {
        resume_id: resumeId,
        filters,
        frequency: form.get("frequency") as Alert["frequency"],
        min_score: Number(form.get("min_score")),
      }));
      alerts.retry();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    }
    setBusy(false);
  };

  return (
    <section aria-labelledby="alerts-title" className="panel mb-8 p-5">
      <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
        <div className="flex items-start gap-3">
          <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-primary text-primary-foreground">
            <Icon name="bell" className="size-5" />
          </span>
          <div>
            <h2 id="alerts-title" className="text-sm font-semibold text-foreground">Get new matches by email</h2>
            <p className="mt-0.5 max-w-md text-xs text-muted-foreground">
              We compare new jobs with this résumé and {pillsOf(filters).length ? "the filters above" : "write to you when one fits"}.
            </p>
          </div>
        </div>
        <form onSubmit={create} className="flex flex-wrap items-center gap-2">
          <select name="frequency" aria-label="How often" disabled={busy} className="field h-9">
            <option value="daily">Daily</option>
            <option value="weekly">Weekly</option>
          </select>
          <select name="min_score" aria-label="How well a job has to fit" disabled={busy} defaultValue={65} className="field h-9">
            {MIN_SCORES.map(({ value, label }) => <option key={value} value={value}>{label}</option>)}
          </select>
          <Button type="submit" size="lg" disabled={busy} className="font-semibold">{busy ? "Creating…" : "Create alert"}</Button>
        </form>
      </div>

      <div role="status">
        {created && (
          <p className="mt-4 flex items-start gap-2 text-sm text-foreground">
            <Icon name="done" className="mt-0.5 size-4" />
            {created.confirmed ? "Alert created. The first email comes when a new job fits."
              : `Almost done: we've sent a link to ${created.destination}. Please click it, so we know the address is yours.`}
          </p>
        )}
      </div>
      {error && <p role="alert" className="mt-4 text-sm text-destructive">{error}</p>}
      {!!alerts.data?.length && (
        <div className="mt-4 border-t border-border pt-4"><AlertList login={login} alerts={alerts} /></div>
      )}
    </section>
  );
}
