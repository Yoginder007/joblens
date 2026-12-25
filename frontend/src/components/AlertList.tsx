"use client";

import { useState } from "react";
import { listAlerts, sendConfirmation, stopAlert, type Alert } from "@/lib/api";
import { pillsOf } from "@/lib/filters";
import type { Session } from "@/lib/session";
import { useAnswer } from "@/lib/useAnswer";
import Problem from "./Problem";
import { Button } from "./ui/button";

/** The person's running alerts. `retry` loads them again. */
export function useAlerts(token: string) {
  return useAnswer(token, listAlerts);
}

export default function AlertList({ login, alerts }: { login: Session; alerts: ReturnType<typeof useAlerts> }) {
  const [message, setMessage] = useState<{ text: string; failed?: boolean } | null>(null);
  const { data = [], error, loading, retry } = alerts;
  const waiting = data.find((alert) => !alert.confirmed);

  const act = async (action: Promise<void>, done: string) => {
    setMessage(null);
    try {
      await action;
      setMessage({ text: done });
    } catch (e) {
      setMessage({ text: e instanceof Error ? e.message : "Something went wrong", failed: true });
    }
    retry();
  };

  if (error) return <Problem message={error.message} onRetry={retry} />;
  return (
    <div>
      {waiting && (
        <p className="mb-3 text-xs text-muted-foreground">
          Emails start once you&apos;ve clicked the link we sent to {waiting.destination}.{" "}
          <button type="button" onClick={() => act(sendConfirmation(login.token), "We've sent the link again.")}
            className="py-1 font-semibold text-foreground underline underline-offset-2">
            Send it again
          </button>
        </p>
      )}
      <ul aria-label="Your alerts" aria-busy={loading} className="space-y-2">
        {data.map((alert) => (
          <li key={alert.id} className="flex items-center justify-between gap-3 rounded-lg border border-border bg-muted/40 py-1.5 pl-3 pr-1.5">
            <p className="min-w-0 text-xs text-muted-foreground">
              <span className="font-semibold capitalize text-foreground">{alert.frequency}</span> · {inWords(alert)}
            </p>
            <Button variant="ghost" onClick={() => act(stopAlert(login.token, alert.id), "Alert stopped.")}
              aria-label={`Stop the ${alert.frequency} alert: ${inWords(alert)}`}>
              Stop
            </Button>
          </li>
        ))}
      </ul>
      {!data.length && !loading && <p className="text-sm text-muted-foreground">You have no alerts yet. You can create one with your matches.</p>}
      <p role="status" className={`text-xs ${message ? "mt-3" : ""} ${message?.failed ? "text-destructive" : "text-muted-foreground"}`}>
        {message?.text}
      </p>
    </div>
  );
}

function inWords({ filters, min_score }: Alert): string {
  const parts = pillsOf(filters).map((pill) => pill.label);
  if (min_score) parts.push(`${min_score}% and better`);
  return parts.join(", ") || "every new match";
}
