"use client";

import { useEffect, useState, type ReactNode } from "react";
import { useServer } from "@/lib/server";
import Logo from "./Logo";
import { Button } from "./ui/button";

/** The page, or a word about the server while that wakes up. The page stays there
 * unseen, so nothing gets lost that somebody has typed already. */
export default function WhenAwake({ children }: { children: ReactNode }) {
  const { status, since } = useServer();
  const waiting = status === "waking" || status === "down";
  return (
    <>
      {waiting && <WakingScreen down={status === "down"} since={since} />}
      <div hidden={waiting}>{children}</div>
    </>
  );
}

function WakingScreen({ down, since }: { down: boolean; since: number }) {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => setSeconds(Math.round((Date.now() - since) / 1000)), 1000);
    return () => clearInterval(timer);
  }, [since]);

  return (
    <div className="mx-auto max-w-md motion-safe:animate-enter">
      <div className="rounded-2xl border border-border bg-card p-10 text-center shadow-sm">
        <Logo className={`mx-auto mb-8 size-14 rounded-xl ${down ? "" : "motion-safe:animate-pulse"}`} />
        <div role="status">
          <h1 className="mb-2 text-base font-semibold text-foreground">
            {down ? "The server is taking unusually long" : "Waking up the server"}
          </h1>
          <p className="text-sm leading-snug text-muted-foreground">
            {down ? "We're still trying to reach it. You can wait here, the page goes on by itself."
              : seconds < 45 ? "It sleeps when nobody is here. This takes up to a minute."
              : "Still warming up, almost there."}
          </p>
        </div>
        {!down && (
          <div aria-hidden className="mt-6 h-1 overflow-hidden rounded-full bg-muted">
            <div className="h-full w-1/3 rounded-full bg-primary motion-safe:animate-pass" />
          </div>
        )}
        <p className="mt-5 text-xs tabular-nums text-muted-foreground">{seconds} seconds</p>
        {down && <Button size="lg" className="mt-5" onClick={() => window.location.reload()}>Try again now</Button>}
      </div>
    </div>
  );
}
